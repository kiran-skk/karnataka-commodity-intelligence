"use client";
import { createContext, useContext, useEffect, useState } from "react";

export const COMMODITIES = [
  { slug: "all", name: "All Commodities" },
  { slug: "arecanut", name: "Arecanut" },
  { slug: "arabica-coffee", name: "Arabica Coffee" },
  { slug: "cocoa", name: "Cocoa" },
];

type Ctx = { commodity: string; setCommodity: (c: string) => void };
const CommodityCtx = createContext<Ctx>({ commodity: "all", setCommodity: () => {} });

export function CommodityProvider({ children }: { children: React.ReactNode }) {
  const [commodity, setC] = useState("all");
  useEffect(() => {
    const saved = window.localStorage.getItem("kci.commodity");
    if (saved) setC(saved);
  }, []);
  const setCommodity = (c: string) => {
    setC(c);
    window.localStorage.setItem("kci.commodity", c);
  };
  return <CommodityCtx.Provider value={{ commodity, setCommodity }}>{children}</CommodityCtx.Provider>;
}

export const useCommodity = () => useContext(CommodityCtx);
