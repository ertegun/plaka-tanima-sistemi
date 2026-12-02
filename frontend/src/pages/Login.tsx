import {
  Alert, Avatar, Box, Button, Card, CardActionArea, CardContent, Checkbox, CircularProgress, FormControlLabel, Stack,
  TextField, Typography,
} from "@mui/material";
import AdminIcon from "@mui/icons-material/AdminPanelSettings";
import GuardIcon from "@mui/icons-material/LocalPolice";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { useAuth } from "../context";
import { Plate } from "../components/common";

interface Account { id: number; username: string; role: "admin" | "guard" }

// shortcut: hatırlanan parola bu tarayıcıda açık metin durur (istek: "şimdilik"); başka PC'lere geçilince token'a çevir
const saved = (u: string) => `parola:${u}`;

const ROLE = { admin: { label: "Yönetici", icon: <AdminIcon fontSize="large" />, color: "primary.main" },
               guard: { label: "Güvenlik görevlisi", icon: <GuardIcon fontSize="large" />, color: "success.main" } };

export default function Login() {
  const { login } = useAuth();
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [sel, setSel] = useState<Account | null>(null);
  const [p, setP] = useState("");
  const [remember, setRemember] = useState(true);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => { api<Account[]>("/api/auth/accounts").then(setAccounts).catch((x) => setErr(x.message)); }, []);

  const tryLogin = async (a: Account, pw: string, keep: boolean) => {
    setBusy(true);
    setErr("");
    try {
      await login(a.username, pw);
      if (keep) localStorage.setItem(saved(a.username), pw); else localStorage.removeItem(saved(a.username));
    } catch (x: any) {
      localStorage.removeItem(saved(a.username));   // parola değişmiş olabilir: bir daha sorulsun
      setSel(a);
      setP("");
      setErr(x.message);
      setBusy(false);
    }
  };

  const pick = (a: Account) => {
    const pw = localStorage.getItem(saved(a.username));
    if (pw) tryLogin(a, pw, true);
    else { setSel(a); setP(""); setErr(""); }
  };

  const submit = (e: FormEvent) => { e.preventDefault(); if (sel) tryLogin(sel, p, remember); };

  const avatar = (a: Account, size: number) => (
    <Avatar sx={{ width: size, height: size, bgcolor: ROLE[a.role].color, color: "#fff" }}>{ROLE[a.role].icon}</Avatar>
  );

  return (
    <Box sx={{ minHeight: "100vh", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 4, p: 3, bgcolor: "background.default" }}>
      <Stack direction="row" spacing={1.5} sx={{ alignItems: "center" }}>
        <Plate value="PLAKA" size="md" />
        <Typography variant="h5">Bariyer</Typography>
      </Stack>

      {!accounts && !err && <CircularProgress />}

      {accounts && !sel && (
        <Stack direction="row" sx={{ flexWrap: "wrap", justifyContent: "center", gap: 2, maxWidth: 900 }}>
          {accounts.map((a) => (
            <Card key={a.id} sx={{ width: 180 }}>
              <CardActionArea onClick={() => pick(a)} disabled={busy}>
                <CardContent sx={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 1.5, py: 3 }}>
                  {avatar(a, 72)}
                  <Typography variant="h6" noWrap sx={{ maxWidth: "100%" }}>{a.username}</Typography>
                  <Typography variant="body2" color="text.secondary">{ROLE[a.role].label}</Typography>
                </CardContent>
              </CardActionArea>
            </Card>
          ))}
        </Stack>
      )}

      {sel && (
        <Card sx={{ width: 340 }}>
          <CardContent>
            <Stack component="form" spacing={2} onSubmit={submit} sx={{ alignItems: "center" }}>
              {avatar(sel, 64)}
              <Typography variant="h6">{sel.username}</Typography>
              <TextField label="Parola" type="password" value={p} onChange={(e) => setP(e.target.value)}
                         autoComplete="current-password" autoFocus required fullWidth />
              <FormControlLabel sx={{ alignSelf: "flex-start" }} label="Parolayı hatırla"
                                control={<Checkbox checked={remember} onChange={(e) => setRemember(e.target.checked)} />} />
              {err && <Alert severity="error" sx={{ width: "100%" }}>{err}</Alert>}
              <Button type="submit" variant="contained" size="large" fullWidth disabled={busy}>Giriş</Button>
              <Button onClick={() => { setSel(null); setErr(""); }} disabled={busy}>Başka hesap</Button>
            </Stack>
          </CardContent>
        </Card>
      )}

      {err && !sel && <Alert severity="error">{err}</Alert>}
    </Box>
  );
}
