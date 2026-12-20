import {
  AppBar, Box, Button, CircularProgress, Drawer, IconButton, List, ListItemButton, ListItemIcon, ListItemText, Toolbar,
  Tooltip, Typography, useColorScheme,
} from "@mui/material";
import CameraIcon from "@mui/icons-material/Videocam";
import HistoryIcon from "@mui/icons-material/History";
import ManualIcon from "@mui/icons-material/LockOpen";
import CarIcon from "@mui/icons-material/DirectionsCar";
import ApartmentIcon from "@mui/icons-material/Apartment";
import GuestIcon from "@mui/icons-material/PersonAddAlt1";
import BlockIcon from "@mui/icons-material/Block";
import LabelIcon from "@mui/icons-material/FactCheck";
import SettingsIcon from "@mui/icons-material/Settings";
import MaintenanceIcon from "@mui/icons-material/SystemUpdateAlt";
import ScienceIcon from "@mui/icons-material/Science";
import PolicyIcon from "@mui/icons-material/Policy";
import CircleIcon from "@mui/icons-material/Circle";
import MenuIcon from "@mui/icons-material/Menu";
import DarkIcon from "@mui/icons-material/DarkMode";
import LightIcon from "@mui/icons-material/LightMode";
import { HashRouter, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useState, type ReactNode } from "react";
import { useAuth, useLive } from "./context";
import Live from "./pages/Live";
import History from "./pages/History";
import ManualOpens from "./pages/ManualOpens";
import Vehicles from "./pages/Vehicles";
import Units from "./pages/Units";
import Guests from "./pages/Guests";
import Blacklist from "./pages/Blacklist";
import Labeling from "./pages/Labeling";
import Settings from "./pages/Settings";
import TestPage from "./pages/TestPage";
import Login from "./pages/Login";
import Maintenance from "./pages/Maintenance";
import Kvkk from "./pages/Kvkk";

const DRAWER_OPEN = 190;
const DRAWER_MINI = 76;

interface NavItem { path: string; label: string; icon: ReactNode; admin?: boolean; el: ReactNode }
const NAV: NavItem[] = [
  { path: "/canli", label: "Canlı", icon: <CameraIcon />, el: <Live /> },
  { path: "/gecmis", label: "Geçmiş", admin: true, icon: <HistoryIcon />, el: <History /> },
  { path: "/manuel", label: "Manuel Açma Raporu", admin: true, icon: <ManualIcon />, el: <ManualOpens /> },
  { path: "/araclar", label: "Araçlar", admin: true, icon: <CarIcon />, el: <Vehicles /> },
  { path: "/daireler", label: "Daireler", admin: true, icon: <ApartmentIcon />, el: <Units /> },
  { path: "/misafirler", label: "Misafirler", admin: true, icon: <GuestIcon />, el: <Guests /> },
  { path: "/kara-liste", label: "Kara Liste", admin: true, icon: <BlockIcon />, el: <Blacklist /> },
  { path: "/etiketle", label: "Etiketleme", icon: <LabelIcon />, admin: true, el: <Labeling /> },
  { path: "/bakim", label: "Güncelleme ve Yedek", icon: <MaintenanceIcon />, admin: true, el: <Maintenance /> },
  { path: "/ayarlar", label: "Ayarlar", icon: <SettingsIcon />, admin: true, el: <Settings /> },
  { path: "/kvkk", label: "KVKK Metni", icon: <PolicyIcon />, admin: true, el: <Kvkk /> },
  { path: "/test", label: "Test", admin: true, icon: <ScienceIcon />, el: <TestPage /> },
];

function Shell() {
  const { user, logout, isAdmin } = useAuth();
  const { connected } = useLive();
  const { mode, systemMode, setMode } = useColorScheme();
  const dark = (mode === "system" ? systemMode : mode) === "dark";
  const loc = useLocation();
  const nav = useNavigate();
  const items = NAV.filter((n) => !n.admin || isAdmin);
  const [open, setOpen] = useState(() => localStorage.getItem("menuAcik") === "1");
  const width = open ? DRAWER_OPEN : DRAWER_MINI;
  const toggle = () => setOpen((o) => { localStorage.setItem("menuAcik", o ? "0" : "1"); return !o; });

  return (
    <Box sx={{ display: "flex" }}>
      <AppBar position="fixed" color="inherit" elevation={0} sx={{ zIndex: (t) => t.zIndex.drawer + 1, borderBottom: 1, borderColor: "divider" }}>
        <Toolbar variant="dense">
          <Tooltip title={open ? "Menüyü daralt" : "Menüyü genişlet"}>
            <IconButton edge="start" onClick={toggle} sx={{ mr: 1 }} aria-label="Menüyü aç/kapat"><MenuIcon /></IconButton>
          </Tooltip>
          <Typography variant="h6" sx={{ fontWeight: 700, flex: 1 }}>Plaka Bariyer</Typography>
          <Tooltip title={connected ? "Canlı bağlantı açık" : "Canlı bağlantı yok"}>
            <CircleIcon sx={{ fontSize: 12, mr: 1.5, color: connected ? "success.main" : "error.main" }} />
          </Tooltip>
          <Tooltip title={dark ? "Açık tema" : "Koyu tema"}>
            <IconButton onClick={() => setMode(dark ? "light" : "dark")} sx={{ mr: 1 }} aria-label="Temayı değiştir">
              {dark ? <LightIcon /> : <DarkIcon />}
            </IconButton>
          </Tooltip>
          <Typography variant="body2" color="text.secondary" sx={{ mr: 2 }}>{user?.username} ({user?.role === "admin" ? "yönetici" : "görevli"})</Typography>
          <Button color="inherit" onClick={logout}>Çıkış</Button>
        </Toolbar>
      </AppBar>
      <Drawer variant="permanent" sx={{
        width, flexShrink: 0, transition: "width .2s",
        "& .MuiDrawer-paper": { width, boxSizing: "border-box", overflowX: "hidden", transition: "width .2s" },
      }}>
        <Toolbar variant="dense" />
        <List dense>
          {items.map((n) => (
            <ListItemButton
              key={n.path} selected={loc.pathname.startsWith(n.path)} onClick={() => nav(n.path)}
              sx={open ? { py: 0.75 } : { flexDirection: "column", py: 1, px: 0.5 }}
            >
              <ListItemIcon sx={{ minWidth: open ? 34 : 0, justifyContent: "center" }}>{n.icon}</ListItemIcon>
              <ListItemText
                primary={n.label}
                sx={{ m: 0, textAlign: open ? "left" : "center" }}
                slotProps={{ primary: { sx: open
                  ? { fontSize: 13.5 }
                  : { fontSize: 10.5, lineHeight: 1.15, mt: 0.25 } } }}
              />
            </ListItemButton>
          ))}
        </List>
      </Drawer>
      <Box component="main" sx={{ flexGrow: 1, p: 3, minWidth: 0 }}>
        <Toolbar variant="dense" />
        <Routes>
          {items.map((n) => <Route key={n.path} path={n.path} element={n.el} />)}
          <Route path="*" element={<Navigate to="/canli" replace />} />
        </Routes>
      </Box>
    </Box>
  );
}

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <Box sx={{ display: "grid", placeItems: "center", height: "100vh" }}><CircularProgress /></Box>;
  if (!user) return <Login />;
  return <HashRouter><Shell /></HashRouter>;
}
