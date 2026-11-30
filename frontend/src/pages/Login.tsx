import { Alert, Box, Button, Card, CardContent, Stack, TextField, Typography } from "@mui/material";
import { useState, type FormEvent } from "react";
import { useAuth } from "../context";
import { Plate } from "../components/common";

export default function Login() {
  const { login } = useAuth();
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    try { await login(u, p); } catch (x: any) { setErr(x.message); } finally { setBusy(false); }
  };

  return (
    <Box sx={{ minHeight: "100vh", display: "grid", placeItems: "center", bgcolor: "background.default" }}>
      <Card sx={{ width: 360 }}>
        <CardContent>
          <Stack component="form" spacing={2} onSubmit={submit}>
            <Stack direction="row" spacing={1.5} sx={{ alignItems: "center" }}>
              <Plate value="PLAKA" size="md" />
              <Typography variant="h6">Bariyer</Typography>
            </Stack>
            <TextField label="Kullanıcı adı" value={u} onChange={(e) => setU(e.target.value)} autoComplete="username" autoFocus required />
            <TextField label="Parola" type="password" value={p} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required />
            {err && <Alert severity="error">{err}</Alert>}
            <Button type="submit" variant="contained" size="large" disabled={busy}>Giriş</Button>
          </Stack>
        </CardContent>
      </Card>
    </Box>
  );
}
