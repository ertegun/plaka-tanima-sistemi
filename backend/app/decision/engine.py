"""Karar motoru (M3): puanlama + sert kurallar (R1–R6) + üç bantlı karar.

Saf mantık: DB'ye ve donanıma dokunmaz, böylece kayıtlı olaylar tekrar
oynatılarak (replay) test edilebilir.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..core.config import DecisionCfg, GateCfg
from ..matching import Candidate, Match, rank
from ..matching.plate import is_valid_tr
from ..matching.tr_format import correct_tr
from ..vision.types import VoteResult

AUTO_OPEN = "auto_open"
SUSPICIOUS = "suspicious"
DENIED = "denied"
LOGGED = "logged"          # tanındı ama açma gerekmiyor (çıkış, cooldown vb.)
TR_FIX_COST_FACTOR = 0.5


@dataclass
class Context:
    gate: GateCfg
    now: float
    last_open_ts: float | None = None
    last_open_ref: tuple[str, int | None] | None = None   # (kind, ref_id)
    inside: set[int] = field(default_factory=set)          # içerideki vehicle_id'ler
    direction: str = "entry"                               # bu geçişin yönü: entry | exit


@dataclass
class Decision:
    action: str
    score: float
    match: Match | None
    reasons: dict
    top: list[Match]

    @property
    def candidate(self) -> Candidate | None:
        return self.match.candidate if self.match else None


def decide(vote: VoteResult, candidates: list[Candidate], cfg: DecisionCfg, ctx: Context) -> Decision:
    reasons: dict = {"read": vote.text, "consistency": vote.consistency, "n_reads": vote.n_reads,
                     "valid_tr_format": is_valid_tr(vote.text), "motion": vote.direction, "rules": []}

    # TR formatına göre düzeltme: "GASA349" → "64SA349". Format bilgisi, rakam yerindeki
    # harfin yanlış okunduğunu kesinleştirdiği için düzeltme maliyetinin yarısı sayılır.
    variants: list[tuple[str, float]] = []
    corr = correct_tr(vote.text, vote.char_confs)
    if corr and corr.changed:
        reasons["read_tr"] = corr.text
        variants.append((corr.text, TR_FIX_COST_FACTOR * corr.cost))

    # Kara listedeki plakanın araç/misafir kaydı da varsa yok sayılır: kara liste kazanır
    banned = {c.plate for c in candidates if c.kind == "blacklist"}
    pool = [c for c in candidates if c.kind == "blacklist" or c.plate not in banned]
    # Anti-passback: girişte zaten içerideki araç aday olamaz
    if cfg.anti_passback and ctx.direction == "entry":
        excluded = [c.plate for c in pool if c.vehicle_id in ctx.inside]
        if excluded:
            reasons["rules"].append({"rule": "anti_passback", "excluded": excluded})
        pool = [c for c in pool if c.vehicle_id not in ctx.inside]

    top = rank(vote.text, pool, vote.char_confs, top_n=5, variants=variants)
    reasons["top"] = [{"plate": m.candidate.plate, "kind": m.candidate.kind,
                       "sim": round(m.similarity, 4), "exact": m.exact_matches} for m in top]
    if not top:
        reasons["rules"].append({"rule": "no_candidates"})
        return Decision(DENIED, 0.0, None, reasons, top)

    best = top[0]
    w = cfg.weights
    w_ocr, w_cons = w.get("ocr", 0.75), w.get("consistency", 0.25)
    score = (w_ocr * best.similarity + w_cons * vote.consistency) / max(1e-9, w_ocr + w_cons)
    reasons["score_parts"] = {"ocr": round(best.similarity, 4), "consistency": vote.consistency}

    # Eşikler (araç/misafir bazında override)
    t_high = cfg.t_high
    if best.candidate.kind == "guest" and cfg.guest_t_high is not None:
        t_high = cfg.guest_t_high
    if best.candidate.t_high_override is not None:
        t_high = best.candidate.t_high_override
    reasons["thresholds"] = {"t_high": t_high, "t_low": cfg.t_low}

    if score >= t_high:
        action = AUTO_OPEN
    elif score >= cfg.t_low:
        action = SUSPICIOUS
    else:
        action = DENIED

    def demote(rule: str, **kw) -> None:
        nonlocal action
        reasons["rules"].append({"rule": rule, **kw})
        if action == AUTO_OPEN:
            action = SUSPICIOUS

    # R1 — minimum OCR kanıtı
    if best.exact_matches < cfg.min_matching_chars:
        demote("R1_min_chars", exact=best.exact_matches, need=cfg.min_matching_chars)
    if cfg.require_city_code and not best.city_ok:
        if best.city_missing:
            # Plakanın solu okunamamış (parlama/kesilme): il kodu bilinmiyor, farklı değil.
            # Sıradan site için kabul edilen risk; okunan kısım R1/R2 ve puan eşiğinden geçmeli.
            reasons["rules"].append({"rule": "R1_city_code_unread"})
        else:
            demote("R1_city_code")
    # R2 — iki aday birbirine çok yakınsa (aynı plakanın tekrar kayıtları hariç)
    rival = next((m for m in top[1:] if m.candidate.plate != best.candidate.plate), None)
    ambiguous = False
    if rival is not None:
        margin = best.similarity - rival.similarity
        reasons["margin"] = round(margin, 4)
        if margin < cfg.margin_min:
            ambiguous = True
            demote("R2_margin", rival=rival.candidate.plate, margin=round(margin, 4))
    # R3 — davranış/görünüm sinyalleri tek başına açamaz: şu an puana dahil değiller.
    # R4/R5 — süresi geçmiş misafir ve pasif araçlar aday listesine hiç alınmaz (servis katmanı).

    # Yön: çıkışta açma kapalıysa sadece kayıt
    if ctx.direction == "exit" and not ctx.gate.open_on_exit and action != DENIED:
        reasons["rules"].append({"rule": "exit_log_only"})
        action = LOGGED

    # Ters yön: kamera geçişte plakanın önden yaklaştığını görür; plaka küçülüyorsa araç kameradan
    # uzaklaşıyordur (ör. çıkan araç giriş kamerasının önünden geçiyor). Açılmaz, kuyruğa da düşmez.
    if ctx.gate.block_wrong_way and ctx.gate.direction != "both" and vote.direction == "leave" \
            and action in (AUTO_OPEN, SUSPICIOUS):
        reasons["rules"].append({"rule": "wrong_way"})
        action = LOGGED

    # R6 — cooldown: aynı kapıda kısa süre içinde ikinci açma
    if action == AUTO_OPEN and ctx.last_open_ts is not None \
            and ctx.now - ctx.last_open_ts < cfg.cooldown_s:
        same = ctx.last_open_ref == (best.candidate.kind, best.candidate.ref_id)
        reasons["rules"].append({"rule": "R6_cooldown", "same_vehicle": same})
        action = LOGGED if same else SUSPICIOUS

    # Kara liste her kuralın üstünde: en iyi aday kara listedeyse asla açılmaz. Puan şüpheli eşiğini
    # geçiyorsa okuma o plakaya ait sayılır ve canlı ekranda alarm verilir. Kayıtlı bir araç da
    # aynı yakınlıktaysa (R2) okuma belirsizdir: görevli karar versin diye şüpheliye düşer.
    if best.candidate.kind == "blacklist":
        reasons["rules"].append({"rule": "blacklist", "alarm": score >= cfg.t_low,
                                 "note": best.candidate.meta.get("note", "")})
        action = SUSPICIOUS if ambiguous and rival.candidate.kind != "blacklist" else DENIED

    return Decision(action, round(score, 4), best, reasons, top)
