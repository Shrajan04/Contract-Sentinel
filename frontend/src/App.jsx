import { useEffect, useState } from "react";
import { NavLink, Route, Routes, Navigate } from "react-router-dom";
import { FileText, Upload, BookOpen, Sun, Moon, User } from "lucide-react";
import Logo from "./components/Logo.jsx";
import { askReviewer, getReviewer } from "./lib/reviewer.js";
import Contracts from "./pages/Contracts.jsx";
import NewAnalysis from "./pages/NewAnalysis.jsx";
import Review from "./pages/Review.jsx";
import Policies from "./pages/Policies.jsx";

const link = ({ isActive }) =>
  `flex items-center gap-2.5 rounded px-2.5 py-2 transition-colors ${
    isActive ? "bg-white/10 text-navink font-medium shadow-[inset_2px_0_0_var(--mint)]" : "text-navmute hover:text-navink"
  }`;

export default function App() {
  const [dark, setDark] = useState(document.documentElement.classList.contains("dark"));
  const [reviewer, setReviewer] = useState(getReviewer);
  useEffect(() => {
    const sync = () => setReviewer(getReviewer());
    addEventListener("cs-reviewer", sync);
    return () => removeEventListener("cs-reviewer", sync);
  }, []);
  const toggle = () => {
    const next = !dark;
    document.documentElement.classList.toggle("dark", next);
    localStorage.setItem("cs-theme", next ? "dark" : "light");
    setDark(next);
  };

  return (
    <div className="grid h-full grid-cols-[210px_minmax(0,1fr)] max-md:grid-cols-1">
      <nav className="flex flex-col gap-0.5 bg-nav p-3 text-navink max-md:hidden">
        <div className="flex items-center gap-2.5 px-2 pb-7 pt-1">
          <Logo />
          <div className="font-disp text-[17px] leading-[1.05]">
            Contract<br />Sentinel
            <small className="mt-1 block font-sans text-[10px] font-medium uppercase tracking-[.18em] text-mint">Compliance review</small>
          </div>
        </div>
        <NavLink to="/contracts" className={link}><FileText size={16} />Contracts</NavLink>
        <NavLink to="/new" className={link}><Upload size={16} />New analysis</NavLink>
        <NavLink to="/policies" className={link}><BookOpen size={16} />Policies</NavLink>
        <button onClick={askReviewer} title="Change reviewer name" className="mt-auto flex items-center gap-2.5 rounded px-2.5 py-2 text-left text-navmute hover:bg-white/10 hover:text-navink">
          <User size={16} className="shrink-0" />
          <span className="min-w-0 flex-1 truncate">{reviewer || "Set your name"}</span>
          {reviewer && <span className="text-[11px] text-mint">Change</span>}
        </button>
        <button onClick={toggle} className="flex items-center gap-2.5 rounded px-2.5 py-2 text-navmute hover:bg-white/10 hover:text-navink">
          {dark ? <Sun size={16} /> : <Moon size={16} />}{dark ? "Light mode" : "Dark mode"}
        </button>
      </nav>
      <main className="min-w-0 overflow-auto">
        <Routes>
          <Route path="/" element={<Navigate to="/contracts" replace />} />
          <Route path="/contracts" element={<Contracts />} />
          <Route path="/new" element={<NewAnalysis />} />
          <Route path="/review/:id" element={<Review />} />
          <Route path="/policies" element={<Policies />} />
        </Routes>
      </main>
    </div>
  );
}