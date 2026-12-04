const 基 = "/api";

export async function 取(path) {
  const r = await fetch(基 + path);
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function 发(path, body = {}) {
  const r = await fetch(基 + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const t = await r.text();
  let data;
  try {
    data = t ? JSON.parse(t) : {};
  } catch {
    data = { raw: t };
  }
  if (!r.ok) {
    // 汇对拦红返回顶层 {ok:false, 错码, 消息}；其余沿用 FastAPI detail。
    const 细 =
      data?.消息 ||
      (typeof data.detail === "string"
        ? data.detail
        : data.detail
          ? JSON.stringify(data.detail)
          : "") ||
      t ||
      r.statusText;
    const 错 = new Error(data?.错码 ? `[${data.错码}] ${细}` : 细);
    错.错码 = data?.错码 || "";
    错.数据 = data;
    throw 错;
  }
  return data;
}
