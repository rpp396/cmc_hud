"use strict";
// Dibuja las figuras que mandan los módulos (plan["figura"]) en un <svg> de 760×360.
//   XY (por defecto): {x:{titulo,log,min,max,sufijo}, y:{…}, igual, lineas:[{nombre,puntos,estilo,relleno,serie,fina}],
//                      verticales:[{x,texto}], esperados:[{x,y,tol,texto}]}  + los puntos medidos de las filas
//   tiempo:           {tipo:"tiempo", barras:[{nombre,t0,t1}], marcas:[{t,texto}], titulo}
//   fasores:          {tipo:"fasores", fasores:[{nombre,a,p,f,clase:"v"|"i"}]}; opciones {escalaV, escalaI} (null = automática)
window.Figuras = (() => {
  const W = 760, H = 360, NS = "http://www.w3.org/2000/svg";
  const SERIE = k => `var(--s${(k % 8) + 1})`;
  const ESTADO = {OK: "var(--bien)", FALLA: "var(--critico)"};

  const s = (tag, attrs = {}, texto) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) e.setAttribute(k, v);
    if (texto !== undefined) e.textContent = texto;
    return e;
  };
  const num = (x, d = 3) => Number(x).toLocaleString("es-AR", {maximumFractionDigits: d});
  const fin = x => typeof x === "number" && isFinite(x);

  function escala(eje, valores, largo, invertir) {
    const log = !!eje.log;
    let vs = valores.filter(fin);
    if (log) vs = vs.filter(v => v > 0);
    let lo = fin(eje.min) ? eje.min : Math.min(...vs), hi = fin(eje.max) ? eje.max : Math.max(...vs);
    if (!vs.length && !(fin(eje.min) && fin(eje.max))) { lo = log ? 0.1 : 0; hi = log ? 10 : 1; }
    if (log) {
      lo = fin(eje.min) ? eje.min : 10 ** Math.floor(Math.log10(lo * 0.8));
      hi = fin(eje.max) ? eje.max : 10 ** Math.ceil(Math.log10(hi * 1.25));
      if (hi <= lo) hi = lo * 10;
    } else {
      if (hi === lo) { hi += 1; lo -= 1; }
      const pad = (hi - lo) * 0.06;
      if (!fin(eje.min)) lo -= lo === 0 ? 0 : pad;
      if (!fin(eje.max)) hi += pad;
    }
    const f = log ? v => Math.log10(v) : v => v;
    const [a, b] = [f(lo), f(hi)];
    const px = v => { const t = (f(Math.max(v, log ? lo / 1e6 : -Infinity)) - a) / (b - a); return invertir ? largo[1] - t * (largo[1] - largo[0]) : largo[0] + t * (largo[1] - largo[0]); };
    return {lo, hi, log, px, ticks: () => marcas(lo, hi, log)};
  }
  function marcas(lo, hi, log) {
    if (log) {
      const out = [];
      for (let d = Math.ceil(Math.log10(lo) - 1e-9); d <= Math.floor(Math.log10(hi) + 1e-9); d++) out.push(10 ** d);
      if (out.length <= 2) for (const d of [...out]) for (const m of [2, 5]) if (d * m < hi) out.push(d * m);
      return out.sort((x, y) => x - y);
    }
    const paso0 = (hi - lo) / 6, p10 = 10 ** Math.floor(Math.log10(paso0));
    const paso = [1, 2, 2.5, 5, 10].map(k => k * p10).find(k => k >= paso0);
    const out = [];
    for (let v = Math.ceil(lo / paso) * paso; v <= hi + paso * 1e-6; v += paso) out.push(Math.abs(v) < paso * 1e-9 ? 0 : v);
    return out;
  }

  function blanco(g, globo, x, y, texto) {   // zona de contacto más grande que la marca
    const c = s("circle", {cx: x, cy: y, r: 12, fill: "transparent", tabindex: 0});
    const svg = g.ownerSVGElement || g;
    const ver = () => {
      globo.textContent = texto; globo.style.display = "block";
      const caja = svg.getBoundingClientRect(), k = caja.width / W;
      const izq = x * k + 14 + globo.offsetWidth > caja.width ? x * k - 14 - globo.offsetWidth : x * k + 14;
      globo.style.left = Math.max(0, izq) + "px"; globo.style.top = Math.max(0, y * k - globo.offsetHeight / 2) + "px";
    };
    const ocultar = () => { globo.style.display = "none"; };
    c.addEventListener("mouseenter", ver); c.addEventListener("focus", ver);
    c.addEventListener("mouseleave", ocultar); c.addEventListener("blur", ocultar);
    g.append(c);
  }
  function marcaMedida(g, x, y, estado) {
    const color = ESTADO[estado] || "var(--texto2)";
    if (estado === "FALLA") g.append(s("path", {d: `M${x - 5} ${y - 5}l10 10M${x + 5} ${y - 5}l-10 10`, stroke: color, "stroke-width": 2.5}));
    else g.append(s("circle", {cx: x, cy: y, r: 5, fill: color, stroke: "var(--sup)", "stroke-width": 2}));
  }
  function textoMedido(f) {
    return `${f.grupo} · ${f.paso}\nesperado ${f.esperado}\nmedido ${f.medido}\n${f.estado === "—" ? "sin evaluar" : f.estado}`;
  }

  // ------------------------------------------------------------ XY
  function xy(svg, globo, fig, medidos) {
    const L = 62, R = 18, T = 16, B = 44;
    const caja = {x0: L, x1: W - R, y0: T, y1: H - B};
    const xs = [], ys = [];
    for (const l of fig.lineas || []) for (const [x, y] of l.puntos) { xs.push(x); ys.push(y); }
    for (const e of fig.esperados || []) { xs.push(e.x); ys.push(e.y - (e.tol || 0), e.y + (e.tol || 0)); }
    for (const f of medidos) { xs.push(f.punto.x); ys.push(f.punto.y); }
    for (const v of fig.verticales || []) if (!fin(fig.x.max) || v.x <= fig.x.max) xs.push(v.x);
    let ex = escala(fig.x || {}, xs, [caja.x0, caja.x1], false), ey = escala(fig.y || {}, ys, [caja.y0, caja.y1], true);
    if (fig.igual) {   // misma escala en los dos ejes (plano R–X, diagrama polar)
      const kx = (ex.hi - ex.lo) / (caja.x1 - caja.x0), ky = (ey.hi - ey.lo) / (caja.y1 - caja.y0), k = Math.max(kx, ky);
      const cx = (ex.lo + ex.hi) / 2, cy = (ey.lo + ey.hi) / 2;
      const ax = {min: cx - k * (caja.x1 - caja.x0) / 2, max: cx + k * (caja.x1 - caja.x0) / 2};
      const ay = {min: cy - k * (caja.y1 - caja.y0) / 2, max: cy + k * (caja.y1 - caja.y0) / 2};
      ex = escala(ax, [], [caja.x0, caja.x1], false); ey = escala(ay, [], [caja.y0, caja.y1], true);
    }
    const id = "c" + Math.random().toString(36).slice(2);
    svg.append(s("clipPath", {id}, undefined)); svg.lastChild.append(s("rect", {x: caja.x0, y: caja.y0, width: caja.x1 - caja.x0, height: caja.y1 - caja.y0}));
    const rejilla = "var(--borde)", suf = e => e.sufijo || "";
    for (const v of ey.ticks()) {
      svg.append(s("line", {x1: caja.x0, x2: caja.x1, y1: ey.px(v), y2: ey.px(v), stroke: rejilla}),
                 s("text", {x: caja.x0 - 8, y: ey.px(v) + 4, "text-anchor": "end"}, num(v) + suf(fig.y || {})));
    }
    for (const v of ex.ticks()) {
      svg.append(s("line", {x1: ex.px(v), x2: ex.px(v), y1: caja.y0, y2: caja.y1, stroke: rejilla}),
                 s("text", {x: ex.px(v), y: caja.y1 + 16, "text-anchor": "middle"}, num(v) + suf(fig.x || {})));
    }
    if (fig.igual || (!ex.log && ex.lo < 0 && ex.hi > 0)) svg.append(s("line", {x1: ex.px(0), x2: ex.px(0), y1: caja.y0, y2: caja.y1, stroke: "var(--tenue)"}));
    if (fig.igual || (!ey.log && ey.lo < 0 && ey.hi > 0)) svg.append(s("line", {x1: caja.x0, x2: caja.x1, y1: ey.px(0), y2: ey.px(0), stroke: "var(--tenue)"}));
    if (fig.x && fig.x.titulo) svg.append(s("text", {x: (caja.x0 + caja.x1) / 2, y: H - 6, "text-anchor": "middle"}, fig.x.titulo));
    if (fig.y && fig.y.titulo) svg.append(s("text", {x: 14, y: (caja.y0 + caja.y1) / 2, "text-anchor": "middle",
                                                        transform: `rotate(-90 14 ${(caja.y0 + caja.y1) / 2})`}, fig.y.titulo));
    const g = s("g", {"clip-path": `url(#${id})`});
    svg.append(g);
    for (const v of fig.verticales || []) {
      if (v.x < ex.lo || v.x > ex.hi) continue;
      g.append(s("line", {x1: ex.px(v.x), x2: ex.px(v.x), y1: caja.y0, y2: caja.y1, stroke: "var(--tenue)", "stroke-dasharray": "4 4"}),
               s("text", {x: ex.px(v.x) - 5, y: caja.y0 + 12, "text-anchor": "end"}, v.texto || ""));
    }
    (fig.lineas || []).forEach((l, k) => {
      const color = l.estilo === "tenue" ? "var(--tenue)" : SERIE(l.serie ?? (l.estilo === "punteada" ? 0 : k));
      const pts = l.puntos.filter(([x, y]) => fin(x) && fin(y) && (!ex.log || x > 0) && (!ey.log || y > 0));
      if (pts.length < 2) return;
      const d = pts.map(([x, y], i) => (i ? "L" : "M") + ex.px(x).toFixed(1) + " " + ey.px(y).toFixed(1)).join("");
      if (l.relleno) g.append(s("path", {d: d + "Z", fill: color, "fill-opacity": 0.12, stroke: "none"}));
      g.append(s("path", {d, fill: "none", stroke: color, "stroke-width": l.fina ? 1.25 : 2, "stroke-linejoin": "round",
                          "stroke-dasharray": l.estilo === "punteada" ? "5 4" : null}));
    });
    for (const e of fig.esperados || []) {
      const x = ex.px(e.x), y = ey.px(e.y);
      if (e.tol) {
        const ya = ey.px(e.y + e.tol), yb = ey.px(ey.log ? Math.max(e.y - e.tol, ey.lo) : e.y - e.tol);
        g.append(s("path", {d: `M${x - 5} ${ya}h10M${x} ${ya}V${yb}M${x - 5} ${yb}h10`, stroke: "var(--texto2)", fill: "none"}));
      } else {
        g.append(s("circle", {cx: x, cy: y, r: 4, fill: "none", stroke: "var(--texto2)", "stroke-width": 1.5}));
      }
      if (e.texto) blanco(g, globo, x, y, e.texto);
    }
    for (const f of medidos) {
      const x = ex.px(f.punto.x), y = ey.px(f.punto.y);
      marcaMedida(g, x, y, f.estado);
      blanco(g, globo, x, y, textoMedido(f));
    }
    const ley = [];
    for (const [k, l] of (fig.lineas || []).entries()) {
      if (!l.nombre) continue;
      const color = l.estilo === "tenue" ? "var(--tenue)" : SERIE(l.serie ?? (l.estilo === "punteada" ? 0 : k));
      ley.push({linea: color, punteada: l.estilo === "punteada", texto: l.nombre});
    }
    if ((fig.esperados || []).length) ley.push({esperado: (fig.esperados || []).some(e => e.tol), texto: (fig.esperados || []).some(e => e.tol) ? "tolerancia esperada" : "punto de ensayo"});
    return ley;
  }

  // ------------------------------------------------------------ línea de tiempo
  function tiempo(svg, globo, fig) {
    const L = 20, R = 20, y0 = 120, alto = 46;
    const barras = fig.barras || [];
    const t1 = Math.max(0.001, ...barras.map(b => b.t1), ...(fig.marcas || []).map(m => m.t));
    const ex = escala({min: 0, max: t1 * 1.04}, [], [L, W - R], false);
    for (const v of ex.ticks()) {
      svg.append(s("line", {x1: ex.px(v), x2: ex.px(v), y1: y0 - 30, y2: y0 + alto + 20, stroke: "var(--borde)"}),
                 s("text", {x: ex.px(v), y: y0 + alto + 36, "text-anchor": "middle"}, num(v) + " s"));
    }
    barras.forEach((b, k) => {
      const x = ex.px(b.t0), w = Math.max(2, ex.px(b.t1) - x - 2);
      svg.append(s("rect", {x, y: y0, width: w, height: alto, rx: 4, fill: SERIE(k), "fill-opacity": 0.85}));
      if (w > 40) svg.append(s("text", {x: x + 8, y: y0 + alto / 2 + 4, class: "etiqueta", style: "fill:#fff"}, b.nombre));
      blanco(svg, globo, x + w / 2, y0 + alto / 2, `${b.nombre}\n${num(b.t0)} s → ${num(b.t1)} s (${num(b.t1 - b.t0)} s)`);
    });
    for (const m of fig.marcas || []) {
      const x = ex.px(m.t);
      svg.append(s("line", {x1: x, x2: x, y1: y0 - 26, y2: y0 + alto + 8, stroke: "var(--critico)", "stroke-width": 2}),
                 s("path", {d: `M${x - 6} ${y0 - 34}h12l-6 9z`, fill: "var(--critico)"}));
      blanco(svg, globo, x, y0 - 30, m.texto);
    }
    svg.append(s("text", {x: W / 2, y: H - 6, "text-anchor": "middle"}, fig.titulo || "tiempo (s)"));
    const ley = barras.map((b, k) => ({bloque: SERIE(k), texto: b.nombre}));
    if ((fig.marcas || []).length) ley.push({linea: "var(--critico)", texto: "disparo"});
    return ley;
  }

  // ------------------------------------------------------------ fasores
  // Escala "linda" hacia arriba: 63.5 → 80, 1 → 1, 2.3 → 2.5.
  function redondo(x) {
    if (!(x > 0)) return 1;
    const p = 10 ** Math.floor(Math.log10(x));
    return [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map(k => k * p).find(k => k >= x * (1 - 1e-9));
  }
  const ESCALAS = {v: [1, 2, 5, 10, 20, 50, 80, 100, 150, 200, 300], i: [0.1, 0.2, 0.5, 1, 2, 5, 10, 12.5, 20, 32]};
  function colorFasor(nombre) {
    const n = parseInt(nombre.slice(1), 10) || 1;
    return nombre === "V4" ? SERIE(3) : SERIE((n - 1) % 3);
  }
  // op: {escalaV, escalaI} con el valor a fondo de escala; null = automática
  function fasores(svg, globo, fig, op = {}) {
    const cx = 200, cy = H / 2, R = 150;
    const lista = fig.fasores || [];
    const auto = {v: !(op.escalaV > 0), i: !(op.escalaI > 0)};
    const esc = {v: auto.v ? redondo(Math.max(0, ...lista.filter(f => f.clase === "v").map(f => f.a))) : op.escalaV,
                 i: auto.i ? redondo(Math.max(0, ...lista.filter(f => f.clase === "i").map(f => f.a))) : op.escalaI};
    const hay = {v: lista.some(f => f.clase === "v"), i: lista.some(f => f.clase === "i")};
    const unidad = c => c === "v" ? "V" : "A";
    // anillos con sus valores
    for (const k of [0.25, 0.5, 0.75, 1]) {
      svg.append(s("circle", {cx, cy, r: R * k, fill: "none", stroke: "var(--borde)", "stroke-dasharray": k === 1 ? null : "2 3"}));
      const partes = ["v", "i"].filter(c => hay[c]).map(c => `${num(esc[c] * k, 3)} ${unidad(c)}`);
      // los valores van sobre la diagonal de 60°, entre las fases de una terna equilibrada
      if (partes.length) svg.append(s("text", {x: cx + R * k * 0.5 + 3, y: cy - R * k * 0.866 - 3, "font-size": 10}, partes.join(" · ")));
    }
    for (let a = 0; a < 360; a += 30) {
      const x = Math.cos(a * Math.PI / 180), y = -Math.sin(a * Math.PI / 180);
      svg.append(s("line", {x1: cx + 4 * x, y1: cy + 4 * y, x2: cx + R * x, y2: cy + R * y, stroke: "var(--borde)", "stroke-width": a % 90 ? 0.5 : 1}));
      const bajo = a % 180 ? 4 : 16;   // 0° y 180° debajo del eje: sobre el eje cae la etiqueta del vector
      if (a % 90 === 0) svg.append(s("text", {x: cx + (R + 14) * x, y: cy + (R + 16) * y + bajo, "text-anchor": "middle"}, (a > 180 ? a - 360 : a) + "°"));
    }
    // vectores (las corrientes encima, punteadas)
    const orden = [...lista].sort((x, y) => (x.clase === "i") - (y.clase === "i"));
    for (const f of orden) {
      if (!(f.a > 0)) continue;
      const color = colorFasor(f.nombre), grupoB = /^I[456]$/.test(f.nombre);
      const rel = f.a / esc[f.clase], fuera = rel > 1.0001;
      const r = R * Math.min(rel, 1.06);
      const ang = f.p * Math.PI / 180, x = cx + r * Math.cos(ang), y = cy - r * Math.sin(ang);
      const punta = 9, a1 = ang + Math.PI - 0.4, a2 = ang + Math.PI + 0.4;
      svg.append(s("line", {x1: cx, y1: cy, x2: x, y2: y, stroke: color, "stroke-width": f.clase === "v" ? 2.5 : 2,
                            "stroke-dasharray": f.clase === "i" ? (grupoB ? "2 3" : "6 4") : null}),
                 s("path", {d: `M${x} ${y}L${x + punta * Math.cos(a1)} ${y - punta * Math.sin(a1)}L${x + punta * Math.cos(a2)} ${y - punta * Math.sin(a2)}Z`, fill: color}),
                 // la etiqueta de la corriente se corre hacia un costado para no pisar la de la tensión en fase
                 s("text", {x: x + 12 * Math.cos(ang) + (f.clase === "i" ? 13 * Math.sin(ang) : 0),
                            y: y - 12 * Math.sin(ang) + 4 + (f.clase === "i" ? 13 * Math.cos(ang) : 0),
                            "text-anchor": Math.cos(ang) < -0.2 ? "end" : Math.cos(ang) > 0.2 ? "start" : "middle", class: "etiqueta"},
                   f.nombre + (fuera ? " ›" : "")));
      blanco(svg, globo, x, y, `${f.nombre}: ${num(f.a)} ${unidad(f.clase)} ∠ ${num(f.p, 1)}°` + (fuera ? `
fuera de escala (${num(esc[f.clase])} ${unidad(f.clase)})` : ""));
    }
    // lista de valores a la derecha
    const x0 = 420, alto = 22;
    let y0 = Math.max(28, cy - (lista.length * alto) / 2 + 8);
    if (!lista.length) svg.append(s("text", {x: cx, y: cy + 4, "text-anchor": "middle"}, "Ninguna salida marcada"));
    else svg.append(s("text", {x: x0 + 24, y: y0 - 18}, "salida"), s("text", {x: x0 + 150, y: y0 - 18, "text-anchor": "end"}, "amplitud"),
                    s("text", {x: x0 + 220, y: y0 - 18, "text-anchor": "end"}, "fase"), s("text", {x: x0 + 300, y: y0 - 18, "text-anchor": "end"}, "frecuencia"));
    for (const f of lista) {
      const color = colorFasor(f.nombre), u = unidad(f.clase);
      const fuera = f.a / esc[f.clase] > 1.0001;
      svg.append(s("line", {x1: x0, y1: y0 - 4, x2: x0 + 18, y2: y0 - 4, stroke: color, "stroke-width": 2.5,
                            "stroke-dasharray": f.clase === "i" ? (/^I[456]$/.test(f.nombre) ? "2 3" : "6 4") : null}),
                 s("text", {x: x0 + 24, y: y0, class: "etiqueta"}, f.nombre),
                 s("text", {x: x0 + 150, y: y0, "text-anchor": "end", class: "etiqueta", style: fuera ? "fill: var(--critico)" : null},
                   `${num(f.a, f.clase === "v" ? 2 : 3)} ${u}`),
                 s("text", {x: x0 + 220, y: y0, "text-anchor": "end", class: "etiqueta"}, `${num(f.p, 1)}°`),
                 s("text", {x: x0 + 300, y: y0, "text-anchor": "end"}, fin(f.f) ? `${num(f.f, 2)} Hz` : ""));
      y0 += alto;
    }
    const ley = [];
    if (hay.v) ley.push({linea: "var(--texto2)", texto: `tensión: ${num(esc.v)} V a fondo de escala${auto.v ? " (automática)" : ""}`});
    if (hay.i) ley.push({linea: "var(--texto2)", punteada: true, texto: `corriente: ${num(esc.i)} A a fondo de escala${auto.i ? " (automática)" : ""}`});
    if (lista.some(f => f.a / esc[f.clase] > 1.0001)) ley.push({estado: "FALLA", texto: "› fuera de escala (se dibuja en el borde)"});
    return ley;
  }

  function leyenda(div, items) {
    div.replaceChildren();
    for (const it of items) {
      const sw = s("svg", {width: 22, height: 12, viewBox: "0 0 22 12"});
      if (it.linea) sw.append(s("line", {x1: 0, y1: 6, x2: 22, y2: 6, stroke: it.linea, "stroke-width": 2, "stroke-dasharray": it.punteada ? "5 3" : null}));
      else if (it.bloque) sw.append(s("rect", {x: 3, y: 1, width: 16, height: 10, rx: 2, fill: it.bloque}));
      else if (it.esperado) sw.append(s("path", {d: "M7 1h8M11 1v10M7 11h8", stroke: "var(--texto2)", fill: "none"}));
      else if (it.hueco) sw.append(s("circle", {cx: 11, cy: 6, r: 4, fill: "none", stroke: "var(--texto2)", "stroke-width": 1.5}));
      else if (it.estado === "FALLA") sw.append(s("path", {d: "M7 2l8 8M15 2l-8 8", stroke: ESTADO.FALLA, "stroke-width": 2.5}));
      else if (it.estado) sw.append(s("circle", {cx: 11, cy: 6, r: 5, fill: ESTADO[it.estado] || "var(--texto2)"}));
      const span = document.createElement("span");
      span.append(sw, document.createTextNode(it.texto));
      div.append(span);
    }
  }

  function dibujar(svg, globo, divLeyenda, fig, filas, opciones) {
    svg.replaceChildren();
    globo.style.display = "none";
    if (!fig) {
      svg.append(s("text", {x: W / 2, y: H / 2, "text-anchor": "middle"}, "Sin figura: revisar los ajustes"));
      leyenda(divLeyenda, []);
      return;
    }
    const medidos = (filas || []).filter(f => f.punto && fin(f.punto.x) && fin(f.punto.y));
    let ley;
    if (fig.tipo === "tiempo") ley = tiempo(svg, globo, fig);
    else if (fig.tipo === "fasores") ley = fasores(svg, globo, fig, opciones);
    else {
      ley = xy(svg, globo, fig, medidos);
      if (ley.length && ley[ley.length - 1].esperado === false) { ley[ley.length - 1] = {hueco: true, texto: ley[ley.length - 1].texto}; }
      if (medidos.some(f => f.estado === "OK")) ley.push({estado: "OK", texto: "medido, dentro"});
      if (medidos.some(f => f.estado === "FALLA")) ley.push({estado: "FALLA", texto: "medido, fuera"});
      if (medidos.some(f => f.estado === "—")) ley.push({estado: "—", texto: "medido, sin evaluar"});
    }
    leyenda(divLeyenda, ley);
  }
  return {dibujar, ESCALAS};
})();
