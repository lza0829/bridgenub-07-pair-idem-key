import React, { useEffect, useState } from "react";
import { 取, 发 } from "../api.js";

const 对拍栏 = [
  ["请求键", "请求键"],
  ["合并键", "合并键"],
  ["对号", "对号"],
  ["甲端", "甲端"],
  ["乙端", "乙端"],
];

export default function 联通屏() {
  const [概, set概] = useState(null);
  const [空桩, set空桩] = useState([]);
  const [错, set错] = useState("");

  // 同键汇对面板状态
  const [键, set键] = useState("PAIR-K1");
  const [首, set首] = useState(null);   // 首打响应（或连打第一发）
  const [重, set重] = useState(null);   // 重放响应（连打第二发）
  const [核, set核] = useState(null);  // /汇对核证 服务端同源核证
  const [流水, set流水] = useState([]);
  const [绿讯, set绿讯] = useState("");
  const [红讯, set红讯] = useState(""); // 预期拦红的当场红判

  const 刷新概 = async () => {
    set错("");
    try {
      set概(await 取("/总览"));
      set空桩(await 取("/空桩"));
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  const 刷汇对 = async (k = 键) => {
    const q = encodeURIComponent(k || "PAIR-K1");
    try {
      set核(await 取(`/汇对核证?请求键=${q}`));
      set流水(await 取(`/并对流水?请求键=${q}`));
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  useEffect(() => {
    刷新概();
    刷汇对("PAIR-K1");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const 跑 = async (fn) => {
    set错("");
    try {
      await fn();
      await 刷新概();
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  const 清汇对态 = () => { set首(null); set重(null); set绿讯(""); set红讯(""); };

  // 单发：首打或重放都走同一端点，服务端按请求键幂等裁决。
  const 单发 = async () => {
    set错(""); set红讯(""); set绿讯("");
    try {
      const r = await 发("/同键成对", { 请求键: 键 });
      if (r.首打) { set首(r); set重(null); set绿讯(`首打成对：${r.对号} · 合并键 ${r.合并键}`); }
      else { set重(r); set绿讯(`同键重放：对号 ${r.对号} 与首打同印（恒一）`); }
      await 刷汇对(); await 刷新概();
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  // 连打两发：同键连点，两响应同屏对拍。
  const 连打对拍 = async () => {
    set错(""); set红讯(""); set绿讯("");
    try {
      const a = await 发("/同键成对", { 请求键: 键 });
      const b = await 发("/同键成对", { 请求键: 键 });
      set首(a); set重(b);
      const 全同 = 对拍栏.every(([f]) => String(a[f] ?? "") === String(b[f] ?? ""));
      set绿讯(全同
        ? "连打两发同屏对拍全同：请求键/合并键/对号/甲端/乙端一致，同键恒一绿"
        : "对拍出现异栏——同键冒出不同对，红！");
      await 刷汇对(); await 刷新概();
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  // 抽掉合并键再放：必须当场红（错码 合并键空），且对数不增。
  const 抽键再放 = async () => {
    set错(""); set红讯(""); set绿讯("");
    try {
      await 发("/抽合并键", { 请求键: 键 });
    } catch (e) {
      set错(`抽键失败：${e.message}`);
      return;
    }
    try {
      await 发("/同键成对", { 请求键: 键 });
      set红讯("抽掉合并键后再放竟然放行——同键可能冒第二对，此屏应红！");
    } catch (e) {
      set红讯(`抽合并键后再放当场红（预期拦截）：${e.message}`);
    }
    await 刷汇对(); await 刷新概();
  };

  const 载袋 = async (袋名, 目标键) => {
    set错(""); set红讯(""); set绿讯("");
    try {
      const rep = await 发("/料袋载入", { 袋名 });
      if (袋名 === "pair_merge_torn") {
        await 发("/拉起核收", {});
        set键(目标键);
      } else if (目标键) {
        set键(目标键);
      }
      清汇对态();
      set绿讯(`料袋 ${袋名} 已载入${袋名 === "pair_merge_torn" ? "并完成拉起核收（半截键立阻断）" : "（正常汇对封印）"}：${JSON.stringify(rep.键 || [])}`);
      await 刷汇对(目标键 || 键); await 刷新概();
    } catch (e) {
      set错(String(e.message || e));
    }
  };

  const 对拍行 = 首 && 重
    ? 对拍栏.map(([名, f]) => {
        const a = String(首[f] ?? "");
        const b = String(重[f] ?? "");
        return { 名, a, b, 同: a === b };
      })
    : null;
  const 对拍全同 = 对拍行 ? 对拍行.every((r) => r.同) : false;

  return (
    <div className="卡">
      <h2>联通屏</h2>
      <p>清台后成对、建桥、挂缆，再占忙强拆看拆缆账；本屏对数与桥纽核/汇对核证同源（都读对端口账），前端不做本地加减。</p>
      <div className="钮行">
        <button className="主" onClick={() => 跑(async () => { await 发("/演示清台"); 清汇对态(); set核(null); set流水([]); })}>演示清台</button>
        <button className="次主" onClick={() => 跑(() => 发("/演示成对"))}>演示成对（无键旧链）</button>
        <button onClick={() => { 刷新概(); 刷汇对(); }}>刷新</button>
      </div>
      {错 && <p className="错">{错}</p>}
      {概 && (
        <div className="格">
          {Object.entries(概).map(([k, v]) => (
            <div className="项" key={k}><span>{k}</span><b>{v}</b></div>
          ))}
        </div>
      )}

      <h2 style={{ marginTop: 22 }}>同键汇对 · 恒一核证（PAIR-K1）</h2>
      <p>客户端带请求键连打：同键只许一活对、一对甲乙端；合并键由桥纽签发（前缀「并对」），禁止手填；抽键或半截半写再放当场红。</p>
      <div className="键行">
        <label className="键标">请求键
          <input className="键框" value={键} onChange={(e) => set键(e.target.value)} placeholder="PAIR-K1" />
        </label>
        <button className="主" onClick={单发}>首打/同键一放</button>
        <button className="次主" onClick={连打对拍}>连打两发·同屏对拍</button>
        <button onClick={抽键再放}>抽合并键再放（应红）</button>
        <button onClick={() => 载袋("pair_merge_hit", "PAIR-K1")}>载正常汇对袋</button>
        <button onClick={() => 载袋("pair_merge_torn", "PAIR-K1-TORN")}>载半截袋·拉起</button>
        <button onClick={() => 刷汇对()}>核证刷新</button>
      </div>
      {绿讯 && <p className="过">{绿讯}</p>}
      {红讯 && <p className="错">{红讯}</p>}

      {核 && (
        <>
          <p className={核.核对位 === "通过" ? "过" : "漂"}>
            桥纽核回：{核.请求键} · 核位 {核.核对位}
            {核.合并键有无 ? " · 合并键在" : " · 合并键空（红）"}
          </p>
          <div className="格">
            <div className="项"><span>请求键</span><b className="小文">{核.请求键}</b></div>
            <div className="项"><span>合并键</span><b className="小文">{核.合并键 || "（空）"}</b></div>
            <div className="项"><span>合并键有无</span><b>{核.合并键有无 ? "有" : "无"}</b></div>
            <div className="项"><span>同键对数</span><b className={核.对数 === 1 ? "" : "漂"}>{核.对数}</b></div>
            <div className="项"><span>对端口总对数</span><b>{核.总对数}</b></div>
            <div className="项"><span>对号</span><b className="小文">{核.对号 || "—"}</b></div>
            <div className="项"><span>甲端</span><b className="小文">{核.甲端 || "—"}</b></div>
            <div className="项"><span>乙端</span><b className="小文">{核.乙端 || "—"}</b></div>
          </div>
          {核.问题?.length > 0 && (
            <ul className="漂">{核.问题.map((x, i) => <li key={i}>{x}</li>)}</ul>
          )}
        </>
      )}

      {对拍行 && (
        <>
          <h3 style={{ margin: "14px 0 8px" }}>首打 ⇄ 重放 同屏对拍
            <span className={对拍全同 ? "过" : "漂"}>（{对拍全同 ? "五栏全同 · 恒一绿" : "存在异栏 · 红"}）</span>
          </h3>
          <div className="表壳">
            <table className="对拍表">
              <thead><tr><th>栏</th><th>首打</th><th>重放</th><th>对拍</th></tr></thead>
              <tbody>
                {对拍行.map((r) => (
                  <tr key={r.名}>
                    <td>{r.名}</td>
                    <td className="等宽">{r.a}</td>
                    <td className="等宽">{r.b}</td>
                    <td className={r.同 ? "过" : "漂"}>{r.同 ? "同" : "异"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <h3 style={{ margin: "18px 0 8px" }}>并对流水（按 {键 || "PAIR-K1"} 过滤）</h3>
      <div className="表壳">
        <table>
          <thead><tr><th>记时</th><th>事件</th><th>结果</th><th>合并键</th><th>对号</th><th>详情</th></tr></thead>
          <tbody>
            {流水.length === 0 && <tr><td colSpan={6} className="空">暂无流水——先首打或载料袋</td></tr>}
            {流水.map((x) => (
              <tr key={x.流水号}>
                <td className="等宽">{x.记时}</td>
                <td>{x.事件}</td>
                <td className={x.结果 === "绿" ? "过" : "漂"}>{x.结果}</td>
                <td className="等宽">{x.合并键 || "（空）"}</td>
                <td className="等宽">{x.对号}</td>
                <td>{x.详情}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 style={{ marginTop: 22 }}>空桩 ({空桩.length})</h2>
      <div className="表壳">
        <table>
          <thead><tr><th>名</th><th>说明</th><th>态</th></tr></thead>
          <tbody>
            {空桩.map((r) => (
              <tr key={r.名}><td>{r.名}</td><td>{r.说明}</td>
                <td className={r.态 === "实装" ? "过" : ""}>{r.态}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
