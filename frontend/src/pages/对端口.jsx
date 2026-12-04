import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";
import Table from "../Table.jsx";

const 列 = ["对号", "请求键", "合并键", "甲端", "乙端", "甲域", "乙域", "态", "成对时"];

export default function 对端口() {
  const [rows, setRows] = useState([]);
  const [错, set错] = useState("");

  const 刷新 = async () => {
    set错("");
    try {
      const [对行, 汇对] = await Promise.all([取("/对端口"), 取("/同键汇对")]);
      // 只读展示侧按对号 join 请求索引封印：甲乙端与合并键同屏对拍；
      // 计数仍以 /对端口 行本身为准，不在前端加减对数。
      const 印 = new Map((汇对.记录 || []).map((r) => [r.对号, r]));
      setRows(对行.map((r) => {
        const i = 印.get(r.对号);
        return { ...r, 请求键: i ? i.请求键 : "（无键旧对）", 合并键: i ? i.合并键 || "（合并键空）" : "—" };
      }));
    } catch (e) {
      set错(String(e.message || e));
    }
  };
  useEffect(() => { 刷新(); }, []);
  return (
    <div className="卡">
      <h2>对端口</h2>
      <p>虚接口两端分挂两网域；演示成对写入甲端/乙端。带请求键（PAIR-K1）的汇对对会在请求索引侧封印合并键，本表按对号同屏并出请求键与合并键供对拍。</p>
      <div className="钮行">
        <button className="主" onClick={async () => { try { await 发("/演示成对"); await 刷新(); } catch (e) { set错(String(e.message || e)); } }}>演示成对（无键旧链）</button>
        <button className="次主" onClick={async () => {
          try { await 发("/同键成对", { 请求键: "PAIR-K1" }); await 刷新(); }
          catch (e) { set错(String(e.message || e)); }
        }}>PAIR-K1 同键成对</button>
        <button onClick={刷新}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      <Table rows={rows} cols={列} />
    </div>
  );
}
