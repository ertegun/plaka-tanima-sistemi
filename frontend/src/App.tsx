import {
  AppBar, Box, Button, CircularProgress, Drawer, List, ListItemButton, ListItemIcon, ListItemText, Toolbar,
  Tooltip, Typography,
} from "@mui/material";
import CameraIcon from "@mui/icons-material/Videocam";
import HistoryIcon from "@mui/icons-material/History";
import ManualIcon from "@mui/icons-material/LockOpen";
import CarIcon from "@mui/icons-material/DirectionsCar";
import ApartmentIcon from "@mui/icons-material/Apartment";
import GuestIcon from "@mui/icons-material/PersonAddAlt1";
import LabelIcon from "@mui/icons-material/FactCheck";
import SettingsIcon from "@mui/icons-material/Settings";
import ScienceIcon from "@mui/icons-material/Science";
import CircleIcon from "@mui/icons-material/Circle";
import { HashRouter, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import type { ReactNode } from "react";
import { useAuth, useLive } from "./context";
import Live from "./pages/Live";
import History from "./pages/History";
import ManualOpens from "./pages/ManualOpens";
import Vehicles from "./pages/Vehicles";
import Units from "./pages/Units";
import Guests from "./pages/Guests";
import Labeling from "./pages/Labeling";
import Settings from "./pages/Settings";
import TestPage from "./pages/TestPage";
import Login from "./pages/Login";

const DRAWER = 220;

interface NavItem { path: string; label: string; icon: ReactNode; admin?: boolean; el: ReactNode }
const NAV: NavItem[] = [
  { path: "/canli", label: "Canlı", icon: <CameraIcon />, el: <Live /> },
  { path: "/gecmis", label: "Geçmiş", icon: <HistoryIcon />, el: <History /> },
  { path: "/manuel", label: "Manuel Açma Raporu", icon: <ManualIcon />, el: <ManualOpens /> },
  { path: "/araclar", label: "Araçlar", icon: <CarIcon />, el: <Vehicles /> },
  { path: "/daireler", label: "Daireler", icon: <ApartmentIcon />, el: <Units /> },
  { path: "/misafirler", label: "Misafirler", icon: <GuestIcon />, el: <Guests /> },
  { path: "/etiketle", label: "Etiketleme", icon: <LabelIcon />, admin: true, el: <Labeling /> },
  { path: "/ayarlar", label: "Ayarlar", icon: <SettingsIcon />, admin: true, el: <Settings /> },
  { path: "/test", label: "Test", icon: <ScienceIcon />, el: <TestPage /> },
];

function Shell() {
  const { user, logout, isAdmin } = useAuth();
  const { connected } = useLive();
  const loc = useLocation();
  const nav = useNavigate();
  const items = NAV.filter((n) => !n.admin || isAdmin);

  return (
    <Box sx={{ display: "flex" }}>
      <AppBar position="fixed" color="inherit" elevation={0} sx={{ zIndex: (t) => t.zIndex.drawer + 1, borderBottom: 1, borderColor: "divider" }}>
        <Toolbar>
          <Typography variant="h6" sx={{ fontWeight: 700, flex: 1 }}>Plaka Bariyer</Typography>
          <Tooltip title={connected ? "Canlı bağlantı açık" : "Canlı bağlantı yok"}>
            <CircleIcon sx={{ fontSize: 12, mr: 1.5, color: connected ? "success.main" : "error.main" }} />
          </Tooltip>
          <Typography variant="body2" color="text.secondary" sx={{ mr: 2 }}>{user?.username} ({user?.role === "admin" ? "admin" : "görevli"})</Typography>
          <Button color="inherit" onClick={logout}>Çıkış</Button>
        </Toolbar>
      </AppBar>
      <Drawer variant="permanent" sx={{ width: DRAWER, flexShrink: 0, "& .MuiDrawer-paper": { width: DRAWER, boxSizing: "border-box" } }}>
        <Toolbar />
        <List>
          {items.map((n) => (
            <ListItemButton key={n.path} selected={loc.pathname.startsWith(n.path)} onClick={() => nav(n.path)}>
              <ListItemIcon sx={{ minWidth: 40 }}>{n.icon}</ListItemIcon>
              <ListItemText primary={n.label} />
            </ListItemButton>
          ))}
        </List>
      </Drawer>
      <Box component="main" sx={{ flexGrow: 1, p: 3, minWidth: 0 }}>
        <Toolbar />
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
