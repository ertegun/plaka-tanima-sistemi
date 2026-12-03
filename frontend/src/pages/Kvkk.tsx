import { Box, Button, Card, CardContent, CardHeader, GlobalStyles, Grid, Paper, Stack, TextField, Typography } from "@mui/material";
import PrintIcon from "@mui/icons-material/Print";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import { useRun } from "../context";

interface Site { name: string; address: string; email: string; phone: string }
interface KvkkInfo { site: Site; retention_days: number; event_retention_days: number; label_retention_days: number }

const dur = (d: number) => (d % 365 === 0 ? `${d / 365} yıl` : `${d} gün`);

// Yazdırırken (PDF olarak kaydet) sadece metin görünsün, koyu temada da siyah-beyaz çıksın
const printCss = {
  "@page": { margin: "16mm" },
  "@media print": {
    "body *": { visibility: "hidden" },
    "#kvkk-doc, #kvkk-doc *": { visibility: "visible", color: "#000 !important", background: "transparent !important" },
    "#kvkk-doc": { position: "absolute", left: 0, top: 0, width: "100%", boxShadow: "none !important", border: "none !important", padding: "0 !important" },
    "#kvkk-doc table td, #kvkk-doc table th": { border: "1px solid #999 !important" },
  },
};

const H = ({ children }: { children: ReactNode }) => <Typography variant="h6" sx={{ mt: 3, mb: 1 }}>{children}</Typography>;
const P = ({ children }: { children: ReactNode }) => <Typography sx={{ mb: 1 }}>{children}</Typography>;
const Ul = ({ items }: { items: ReactNode[] }) => (
  <Box component="ul" sx={{ mt: 0, mb: 1.5, pl: 3 }}>{items.map((x, i) => <Typography component="li" key={i} sx={{ mb: 0.5 }}>{x}</Typography>)}</Box>
);
const Blank = ({ v, label }: { v: string; label: string }) => (v ? <>{v}</> : <Box component="span" sx={{ bgcolor: "warning.light", color: "#000", px: 0.5 }}>[{label}]</Box>);

function Doc({ k }: { k: KvkkInfo }) {
  const s = k.site;
  const name = <Blank v={s.name} label="SİTE ADI" />;
  const addr = <Blank v={s.address} label="ADRES" />;
  const contact = [s.email, s.phone].filter(Boolean).join(" · ");
  const rows: [string, ReactNode][] = [
    ["Geçiş anına ait kamera görüntüleri", <><b>{dur(k.retention_days)}</b>; süre dolunca otomatik olarak silinir</>],
    ["Plaka okuma doğruluğunu iyileştirmek amacıyla yönetici tarafından incelenip işaretlenen sınırlı sayıdaki geçiş kaydı ve görüntüsü", <><b>{dur(k.label_retention_days)}</b>; süre dolunca otomatik olarak silinir</>],
    ["Geçiş kayıtları (plaka, tarih-saat, kapı, yön, karar)", <><b>{dur(k.event_retention_days)}</b>; süre dolunca otomatik olarak silinir</>],
    ["Sakin, daire ve araç bilgileri", <>Sakinlik devam ettiği sürece; siteden ayrılıştan sonra en geç <b>6 ay</b> içinde yönetim tarafından silinir</>],
    ["Misafir geçiş izinleri", <>İznin süresi dolduktan veya kullanıldıktan sonra <b>{dur(k.event_retention_days)}</b>; süre dolunca otomatik olarak silinir</>],
  ];
  return (
    <Paper id="kvkk-doc" variant="outlined" sx={{ p: { xs: 2, md: 4 }, maxWidth: 860 }}>
      <Typography variant="h5" sx={{ fontWeight: 700 }}>Plaka Tanıma ve Bariyer Sistemi — KVKK Aydınlatma Metni</Typography>
      <Box sx={{ my: 2 }}>
        <Typography><b>Veri sorumlusu:</b> {name} Site Yönetimi</Typography>
        <Typography><b>Adres:</b> {addr}</Typography>
        {contact && <Typography><b>İletişim:</b> {contact}</Typography>}
      </Box>
      <P>{name} Site Yönetimi olarak, site girişlerindeki plaka tanıma ve bariyer sistemi aracılığıyla işlenen kişisel verileriniz hakkında sizi 6698 sayılı Kişisel Verilerin Korunması Kanunu'nun ("KVKK") 10. maddesi uyarınca bilgilendiririz.</P>

      <H>1. Hangi kişisel verileri işliyoruz?</H>
      <P><b>Siteye giren ve çıkan tüm araçlar için (sakin, misafir, ziyaretçi, hizmet aracı):</b></P>
      <Ul items={[
        "Araç plakası (kameradan okunan metin)",
        "Geçiş anına ait kamera görüntüsü ve plaka bölgesinin yakın görüntüsü. Görüntüde aracın içindeki veya çevresindeki kişiler de yer alabilir.",
        "Geçiş tarihi ve saati, geçilen kapı, giriş/çıkış yönü",
        "Bariyerin otomatik mi, görevli tarafından mı açıldığı ya da reddedildiği",
      ]} />
      <P><b>Site sakinleri için ayrıca:</b></P>
      <Ul items={[
        "Blok ve daire numarası, daire sahibinin veya sakinin adı soyadı, telefon numarası",
        "Daireye kayıtlı araçların plakası, marka/modeli, rengi ve tipi",
        "Aracın sitenin içinde mi dışında mı olduğu bilgisi",
      ]} />
      <P><b>Misafirler için ayrıca:</b></P>
      <Ul items={["Misafir aracının plakası, misafiri kaydeden daire ve geçiş izninin geçerlilik süresi"]} />
      <P>Sistem <b>yüz tanıma yapmaz</b>, biyometrik veri ve diğer özel nitelikli kişisel verileri işlemez. T.C. kimlik numarası ve e-posta adresi alınmaz.</P>

      <H>2. Hangi amaçlarla işliyoruz?</H>
      <Ul items={[
        "Site girişlerinde araç geçiş kontrolünün sağlanması ve kayıtlı araçlar için bariyerin otomatik açılması",
        "Site ve sakinlerin güvenliğinin sağlanması, yetkisiz girişlerin önlenmesi",
        "Misafir girişlerinin yönetilmesi",
        "Hırsızlık, hasar, kaza gibi olayların incelenmesi; gerektiğinde yetkili makamlara bilgi verilmesi",
        "Plaka okuma doğruluğunun ölçülmesi ve iyileştirilmesi (bkz. Madde 5)",
      ]} />

      <H>3. Hukuki sebep ve toplama yöntemi</H>
      <P>Kişisel verileriniz;</P>
      <Ul items={[
        <><b>Plaka ve geçiş görüntüleri:</b> siteye giriş noktalarındaki kameralar aracılığıyla <b>otomatik yollarla</b>,</>,
        <><b>Sakin ve araç bilgileri:</b> tarafınızca site yönetimine sözlü veya yazılı olarak bildirilmesi ya da daha önce kullanılan geçiş sisteminin kayıtlarından aktarılması yoluyla,</>,
        <><b>Misafir bilgileri:</b> misafiri kaydeden sakin veya görevli tarafından</>,
      ]} />
      <P>toplanır. Bu veriler KVKK'nın 5. maddesinin 2. fıkrasındaki şu hukuki sebeplere dayanılarak işlenir:</P>
      <Ul items={[
        <><b>(c)</b> Sözleşmenin kurulması veya ifasıyla doğrudan ilgili olması: sakinlerle site yönetimi arasındaki ilişki ve site ortak alanlarının kullanımı</>,
        <><b>(e)</b> Bir hakkın tesisi, kullanılması veya korunması için zorunlu olması: olayların incelenmesi</>,
        <><b>(f)</b> İlgili kişinin temel hak ve özgürlüklerine zarar vermemek kaydıyla, veri sorumlusunun meşru menfaatleri için zorunlu olması: site güvenliği ve giriş kontrolü</>,
      ]} />

      <H>4. Kişisel veriler kimlere aktarılır?</H>
      <Ul items={[
        <>Sistem <b>site içindeki yerel bir sunucuda, internete bağlı olmadan</b> çalışır. Veriler bulut hizmetlerine gönderilmez ve <b>yurt dışına aktarılmaz</b>.</>,
        "Kayıtlara yalnızca yetkili site yönetimi ve güvenlik görevlileri erişebilir. Her kullanıcının kendi hesabı vardır; görevlilerin bariyeri elle açma işlemleri kayıt altına alınır.",
        "Kişisel verileriniz, yalnızca hukuken yetkili kamu kurum ve kuruluşlarına (kolluk kuvvetleri, savcılık, mahkemeler) talep etmeleri hâlinde ve kanunda öngörülen sınırlar içinde aktarılabilir.",
      ]} />

      <H>5. Ne kadar süre saklıyoruz?</H>
      <Box component="table" sx={{ borderCollapse: "collapse", width: "100%", mb: 1.5, "& td, & th": { border: 1, borderColor: "divider", p: 1, verticalAlign: "top", textAlign: "left" } }}>
        <thead><tr><th>Veri</th><th>Saklama süresi</th></tr></thead>
        <tbody>{rows.map(([a, b]) => <tr key={a}><td>{a}</td><td>{b}</td></tr>)}</tbody>
      </Box>
      <P>Süresi dolan veriler silinir, yok edilir veya anonim hâle getirilir. Bir olay incelemesi ya da hukuki süreç devam ediyorsa ilgili kayıtlar bu süreç sonuçlanana kadar saklanabilir.</P>

      <H>6. KVKK'nın 11. maddesi kapsamındaki haklarınız</H>
      <P>Veri sorumlusuna başvurarak;</P>
      <Ul items={[
        "Kişisel verilerinizin işlenip işlenmediğini öğrenme,",
        "İşlenmişse buna ilişkin bilgi talep etme,",
        "İşlenme amacını ve amacına uygun kullanılıp kullanılmadığını öğrenme,",
        "Yurt içinde veya yurt dışında aktarıldığı üçüncü kişileri bilme,",
        "Eksik veya yanlış işlenmişse düzeltilmesini isteme,",
        "KVKK'nın 7. maddesindeki şartlar çerçevesinde silinmesini veya yok edilmesini isteme,",
        "Düzeltme, silme veya yok etme işlemlerinin, verilerin aktarıldığı üçüncü kişilere bildirilmesini isteme,",
        "İşlenen verilerin münhasıran otomatik sistemler vasıtasıyla analiz edilmesi suretiyle aleyhinize bir sonucun ortaya çıkmasına itiraz etme,",
        "Kanuna aykırı işleme sebebiyle zarara uğramanız hâlinde zararın giderilmesini talep etme",
      ]} />
      <P>haklarına sahipsiniz.</P>
      <P><b>Otomatik kararlar hakkında:</b> Plakası okunamayan veya kayıtlı bir araçla kesin eşleşmeyen araçlar için bariyer otomatik açılmaz. Bu durumda güvenlik görevlisi aracı görerek karar verir. Bariyerin açılmaması hâlinde görevliye veya site yönetimine başvurabilirsiniz.</P>

      <H>7. Başvuru</H>
      <P>Haklarınıza ilişkin taleplerinizi, Veri Sorumlusuna Başvuru Usul ve Esasları Hakkında Tebliğ'e uygun olarak;</P>
      <Ul items={[
        <>Yazılı ve ıslak imzalı olarak <b>{addr}</b> adresine elden veya posta yoluyla{s.email ? "," : ""}</>,
        ...(s.email ? [<><b>{s.email}</b> adresine, daha önce site yönetimine bildirdiğiniz e-posta adresinizden</>] : []),
      ]} />
      <P>iletebilirsiniz. Başvurunuz en geç <b>30 gün</b> içinde ücretsiz olarak sonuçlandırılır. İşlemin ayrıca bir maliyet gerektirmesi hâlinde Kişisel Verileri Koruma Kurulu'nca belirlenen tarife uygulanabilir.</P>
      <Typography variant="body2" sx={{ mt: 3, fontStyle: "italic" }}>Bu metin {new Date().toLocaleDateString("tr-TR")} tarihinde sistemin geçerli ayarlarından oluşturulmuştur.</Typography>
    </Paper>
  );
}

export default function Kvkk() {
  const [k, setK] = useState<KvkkInfo | null>(null);
  const [site, setSite] = useState<Site>({ name: "", address: "", email: "", phone: "" });
  const run = useRun();

  useEffect(() => {
    api<KvkkInfo>("/api/settings/kvkk").then((r) => { setK(r); setSite(r.site); }).catch(() => {});
  }, []);

  const save = async () => {
    const r = await run(() => api<Site>("/api/settings/site", { method: "PUT", json: site }), "Kaydedildi");
    if (r && k) setK({ ...k, site: r });
  };

  const pdf = () => {
    const t = document.title;
    document.title = `KVKK Aydınlatma Metni${k?.site.name ? " - " + k.site.name : ""}`;   // PDF dosya adı
    window.print();
    document.title = t;
  };

  const field = (key: keyof Site, label: string, help?: string) => (
    <Grid size={{ xs: 12, md: 6 }}>
      <TextField fullWidth size="small" label={label} helperText={help} value={site[key]} onChange={(e) => setSite({ ...site, [key]: e.target.value })} />
    </Grid>
  );

  return (
    <Stack spacing={2}>
      <GlobalStyles styles={printCss} />
      <Card>
        <CardHeader title="KVKK aydınlatma metni"
          subheader="Saklama süreleri config.yaml'dan otomatik gelir. Site bilgisini buradan düzenleyin."
          action={<Button variant="contained" startIcon={<PrintIcon />} onClick={pdf} disabled={!k}>PDF indir</Button>} />
        <CardContent sx={{ pt: 0 }}>
          <Grid container spacing={2}>
            {field("name", "Site adı", "Ör. BGK Park Evleri")}
            {field("address", "Adres")}
            {field("email", "E-posta (isteğe bağlı)", "Boşsa başvuru yalnızca adrese yazılır")}
            {field("phone", "Telefon (isteğe bağlı)")}
          </Grid>
          <Button sx={{ mt: 2 }} variant="outlined" onClick={save}>Kaydet</Button>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
            PDF indir → yazdırma penceresinde hedef olarak "PDF olarak kaydet"i seçin.
          </Typography>
        </CardContent>
      </Card>
      {k && <Doc k={k} />}
    </Stack>
  );
}
