"use strict";
// Página de cmc_hud: menú de pruebas, formulario generado desde los CAMPOS de cada módulo, plan, ejecución en vivo,
// resultados e historial. Habla con interfaz.py por JSON; los pedidos que cambian algo llevan window.TOKEN.
const $ = id => document.getElementById(id);
const el = (tag, attrs = {}, ...hijos) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v; else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...hijos.filter(h => h !== null && h !== undefined));
  return e;
};
const agregar = (padre, ...hijos) => padre.append(...hijos.filter(h => h !== null && h !== undefined));
const n = (x, d = 3) => Number(x).toLocaleString("es-AR", {maximumFractionDigits: d});
const guardarLocal = (k, v) => { try { localStorage.setItem("cmc_hud." + k, v); } catch (e) { /* sin almacenamiento */ } };
const leerLocal = k => { try { return localStorage.getItem("cmc_hud." + k); } catch (e) { return null; } };

let modulos = [], actual = null, campos = {};
let plan = null, errorPlan = null, estado = null;
let vista = null, vistaVigente = false;   // resultado que muestran tabla y figura; vigente = corresponde al formulario
let espera = null, reloj = null, pedido = 0;

async function api(ruta, cuerpo) {
  const r = await fetch(ruta, cuerpo === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json", "X-Token": window.TOKEN}, body: JSON.stringify(cuerpo)});
  const d = await r.json();
  if (!r.ok) throw new Error(d.error || r.statusText);
  return d;
}
function mostrarError(texto) { $("errorForm").textContent = texto || ""; $("errorForm").hidden = !texto; }
const corriendo = () => !!(estado && estado.corriendo);
const corriendoAca = () => corriendo() && estado.modulo === actual.id;

// ---------------------------------------------------------------- menú
function menu() {
  if (!cambiado("menu", [actual && actual.id, corriendo() && estado.modulo])) return;
  const nav = $("menu"); nav.replaceChildren();
  for (const m of modulos) {
    const b = el("button", {"aria-current": actual && m.id === actual.id ? "true" : "false", title: m.descripcion},
                 el("span", {text: m.titulo}), corriendo() && estado.modulo === m.id ? el("i", {class: "marca", title: "en curso"}) : null);
    b.addEventListener("click", () => elegir(m.id));
    nav.append(b);
  }
}
function elegir(id, ajustes) {
  actual = modulos.find(m => m.id === id) || modulos[0];
  guardarLocal("modulo", actual.id);
  $("titulo").textContent = actual.titulo;
  $("descripcion").textContent = actual.descripcion;
  $("principal").classList.toggle("ancha", actual.campos.some(g => g.campos.some(c => c.ancha)));
  construir();
  listaGuardados();
  vista = null; vistaVigente = false; plan = null; mostrarError("");
  if (estado && estado.modulo === actual.id && (estado.corriendo || estado.veredicto)) {
    poner(estado.ajustes || actual.defectos);
    vista = deEstado(estado); vistaVigente = true;
  } else poner(ajustes || actual.defectos);
  $("notaGuardar").textContent = "";
  menu(); pintar(); calcular(); historial();
}

// ---------------------------------------------------------------- formulario
function construir() {
  campos = {};
  const f = $("formulario"); f.replaceChildren();
  for (const g of actual.campos) {
    const cont = el("div", {class: "grupo"});
    for (const c of g.campos) cont.append(control(c));
    if (g.avanzado) {
      const b = el("button", {type: "button", text: "Valores por defecto"});
      b.addEventListener("click", () => { for (const c of g.campos) campos[c.id].set(actual.defectos[c.id]); cambio(); });
      f.append(el("details", {}, el("summary", {text: g.titulo}), cont, b,
                  el("p", {class: "nota", text: "Un campo vacío usa el valor por defecto que se ve en gris."})));
    } else f.append(el("section", {}, el("h2", {text: g.titulo}), cont));
  }
  visibilidad();
}
function textoDefecto(def) {
  if (def === null || def === undefined || def === "" || typeof def === "object" && !Array.isArray(def)) return "";
  if (Array.isArray(def)) return def.length && typeof def[0] !== "object" ? "por defecto " + def.map(x => n(x)).join("; ") : "";
  return typeof def === "number" ? `por defecto ${n(def)}` : "";
}
function celda(col, valor) {
  // control de una celda de tabla (o de un campo simple): devuelve {nodo, get, set}
  let nodo, get, set;
  if (col.tipo === "num" || col.tipo === "texto" || col.tipo === "lista") {
    nodo = el("input", {type: col.tipo === "num" ? "number" : "text", step: col.tipo === "num" ? (col.paso ?? "any") : null,
                        min: col.min, max: col.max, "aria-label": col.etiqueta});
    get = () => nodo.value.trim() === "" ? null : nodo.value.trim();
    set = v => { nodo.value = v === null || v === undefined ? "" : Array.isArray(v) ? v.join("; ") : String(v); };
  } else if (col.tipo === "sel") {
    nodo = el("select", {"aria-label": col.etiqueta}, ...col.opciones.map(([v, t]) => el("option", {value: String(v), text: t})));
    get = () => nodo.value;
    set = v => { if (v !== null && v !== undefined && [...nodo.options].some(o => o.value === String(v))) nodo.value = String(v); };
  } else if (col.tipo === "bool") {
    nodo = el("input", {type: "checkbox", "aria-label": col.etiqueta});
    get = () => nodo.checked;
    set = v => { nodo.checked = !!v; };
  } else {   // fijo
    let guardado = valor;
    nodo = el("span", {text: valor ?? ""});
    get = () => guardado;
    set = v => { guardado = v; nodo.textContent = v ?? ""; };
  }
  set(valor);
  return {nodo, get, set};
}
function control(c) {
  const def = actual.defectos[c.id];
  const id = "f_" + c.id;
  const entera = ["tabla", "varias", "bool"].includes(c.tipo) || c.ancha;
  const wrap = el("div", {class: entera ? "campo entera" : "campo"});
  let get, set;
  if (c.tipo === "varias") {
    const cajas = c.opciones.map(([v, t]) => { const i = el("input", {type: "checkbox", value: String(v)}); return [i, el("label", {}, i, t)]; });
    wrap.append(el("label", {text: c.etiqueta}), el("div", {class: "opciones"}, ...cajas.map(x => x[1])));
    get = () => cajas.filter(([i]) => i.checked).map(([i]) => i.value);
    set = v => { for (const [i] of cajas) i.checked = (v || []).map(String).includes(i.value); };
  } else if (c.tipo === "bool") {
    const i = el("input", {type: "checkbox", id});
    wrap.append(el("label", {class: "casilla", for: id}, i, c.etiqueta));
    get = () => i.checked;
    set = v => { i.checked = !!v; };
  } else if (c.tipo === "tabla") {
    const cuerpo = el("tbody");
    let filas = [];
    const agregar = valores => {
      const celdas = {}, tr = el("tr");
      for (const col of c.columnas) {
        const x = celda(col, (valores || {})[col.id] ?? null);
        celdas[col.id] = x;
        tr.append(el("td", {class: col.tipo === "fijo" ? "fijo" : null}, x.nodo));
      }
      const fila = {tr, celdas};
      if (!c.fija) {
        const q = el("button", {type: "button", class: "quitar", title: "Quitar la fila", text: "✕"});
        q.addEventListener("click", () => { filas = filas.filter(f => f !== fila); tr.remove(); cambio(); });
        tr.append(el("td", {}, q));
      }
      filas.push(fila); cuerpo.append(tr);
    };
    const tabla = el("table", {}, el("thead", {}, el("tr", {}, ...c.columnas.map(col => el("th", {text: col.etiqueta})), c.fija ? null : el("th"))), cuerpo);
    wrap.append(el("label", {text: c.etiqueta}), el("div", {class: "ftabla"}, tabla));
    if (!c.fija) {
      const b = el("button", {type: "button", class: "agregar", text: "＋ Agregar fila"});
      b.addEventListener("click", () => {
        const ultima = filas.length ? Object.fromEntries(Object.entries(filas[filas.length - 1].celdas).map(([k, x]) => [k, x.get()])) : {};
        if ("nombre" in ultima) ultima.nombre = "";
        agregar(ultima); cambio();
      });
      wrap.append(b);
    }
    get = () => filas.map(f => Object.fromEntries(Object.entries(f.celdas).map(([k, x]) => [k, x.get()])));
    set = v => { cuerpo.replaceChildren(); filas = []; for (const r of (v || [])) agregar(r); };
  } else {
    const x = celda(c, null);
    x.nodo.id = id;
    x.nodo.placeholder = c.vacio ?? textoDefecto(def);
    wrap.append(el("label", {for: id, text: c.etiqueta}), x.nodo);
    get = x.get; set = x.set;
  }
  if (c.ayuda) wrap.append(el("div", {class: "ayuda", text: c.ayuda}));
  campos[c.id] = {def: c, get, set, wrap};
  return wrap;
}
function visibilidad() {
  for (const {def, wrap} of Object.values(campos)) {
    if (!def.si) continue;
    wrap.hidden = !Object.entries(def.si).every(([k, v]) => {
      const valor = campos[k] ? String(campos[k].get()) : "";
      return String(v).startsWith("!") ? valor !== String(v).slice(1) : valor === String(v);
    });
  }
}
function leer() {
  const a = {rele: $("rele").value};
  for (const [k, c] of Object.entries(campos)) a[k] = c.get();
  return a;
}
function poner(a) {
  $("rele").value = a.rele ?? "";
  for (const [k, c] of Object.entries(campos)) c.set(k in a ? a[k] : actual.defectos[k]);
  visibilidad();
}
function cambio() {
  vistaVigente = false;
  visibilidad();
  clearTimeout(espera);
  espera = setTimeout(calcular, 300);
}
async function calcular() {
  const mio = ++pedido, id = actual.id;
  try {
    const r = await api("/api/plan", {modulo: id, ajustes: leer()});
    if (mio !== pedido || id !== actual.id) return;
    plan = r.plan; errorPlan = null; mostrarError("");
  } catch (e) {
    if (mio !== pedido || id !== actual.id) return;
    plan = null; errorPlan = e.message; mostrarError(e.message);
  }
  pintar();
}
function listaGuardados(elegido) {
  const s = $("cargar");
  s.replaceChildren(el("option", {value: "", text: "valores por defecto"}), ...actual.guardados.map(g => el("option", {value: g, text: g})));
  s.value = elegido || "";
}

// ---------------------------------------------------------------- acciones
function boton(texto, clase, fn, deshabilitado) {
  const b = el("button", {type: "button", class: clase, text: texto});
  b.disabled = !!deshabilitado;
  b.addEventListener("click", fn);
  return b;
}
// Solo se redibuja una parte si cambió lo que muestra: el sondeo es frecuente y rehacer botones se come los clics.
const firmas = {};
function cambiado(clave, valor) { const f = JSON.stringify(valor); if (firmas[clave] === f) return false; firmas[clave] = f; return true; }
function acciones() {
  const ocupado = corriendo(), sinPlan = !plan;
  if (!cambiado("acciones", [actual.id, ocupado, corriendoAca(), sinPlan, estado && estado.deteniendo])) return;
  const a = $("acciones"); a.replaceChildren();
  if (actual.manual && corriendoAca()) {
    a.append(boton("Aplicar cambios", "primario", () => orden("aplicar"), sinPlan || estado.deteniendo),
             boton("Apagar", "parar", () => orden("apagar"), estado.deteniendo));
  } else if (actual.manual) {
    a.append(boton("Encender en el simulador", "primario", () => iniciar(true, ""), sinPlan || ocupado),
             boton("Encender en la valija…", "real", pedirReal, sinPlan || ocupado));
  } else {
    a.append(boton("Simular", "primario", () => iniciar(true, ""), sinPlan || ocupado),
             boton("Ejecutar en la valija…", "real", pedirReal, sinPlan || ocupado));
  }
  a.append(boton("Guardar ajustes", "", guardar, sinPlan));
}
async function guardar() {
  try {
    const r = await api("/api/guardar", {modulo: actual.id, ajustes: leer()});
    actual.guardados = r.guardados;
    listaGuardados(r.nombre);
    $("notaGuardar").textContent = `Guardado como «${r.nombre}» en ajustes\\${actual.id}`;
  } catch (e) { $("notaGuardar").textContent = e.message; }
}
async function iniciar(sim) {
  try {
    await api("/api/iniciar", {modulo: actual.id, ajustes: leer(), sim});
    vista = {filas: [], veredicto: null}; vistaVigente = true;
    await sondear();
  } catch (e) { mostrarError(e.message); }
}
async function detener() { try { await api("/api/detener", {}); } catch (e) { mostrarError(e.message); } await sondear(); }
async function orden(o) {
  try { await api("/api/orden", {orden: o, ajustes: leer()}); } catch (e) { mostrarError(e.message); }
  await sondear();
}
function hasta(p) {
  const partes = [];
  if (p.v_max > 0) partes.push(`${n(p.v_max, 1)} V`);
  if (p.i_max > 0) partes.push(`${n(p.i_max, 2)} A`);
  return partes.length ? "hasta " + partes.join(" y ") : "sin salidas";
}
function pedirReal() {
  if (!plan) return;
  $("dlgTitulo").textContent = actual.manual ? "Encender las salidas de la valija" : "Inyectar con la valija real";
  const lineas = [...plan.cableado];
  if (!actual.manual && actual.id !== "secuencia") lineas.push(`Contacto de disparo del relé a BI${leer().bi_disparo || actual.defectos.bi_disparo}.`);
  lineas.push("Test Universe cerrado.");
  $("dlgTexto").replaceChildren(
    el("p", {text: actual.manual ? `Salidas encendidas ${hasta(plan)}, durante ${n(plan.dur_max_s, 0)} s como máximo.`
                                 : `${actual.titulo}: ${plan.inyecciones} inyecciones, ${hasta(plan)}.`}),
    el("ul", {}, ...lineas.map(t => el("li", {text: t}))),
    ...plan.avisos.map(t => el("div", {class: "aviso", text: t})));
  $("dlg").showModal();
  $("dlgNo").focus();   // Enter no inyecta por accidente
}

// ---------------------------------------------------------------- cartel, tabla, vivo
function deEstado(e) {
  return {filas: e.filas, veredicto: e.veredicto, error: e.error, sim: e.sim, archivo: e.archivo, figura: e.figura, detencion: e.detencion};
}
// Cartel emergente cuando una prueba se corta sola (error, sobrecarga, tiempo máximo…), no cuando la detiene el usuario.
const TITULO_DETENCION = {error: "La prueba se detuvo por un error", aviso: "La inyección se detuvo", info: "La inyección terminó"};
let detencionVista = null;
function mostrarDetencion(e) {
  const d = e.detencion;
  if (!d || detencionVista === e.archivo) return;
  detencionVista = e.archivo;
  const m = modulos.find(x => x.id === e.modulo) || {};
  $("dlgAlto").className = "alto " + d.tipo;
  $("altoTitulo").textContent = TITULO_DETENCION[d.tipo] || TITULO_DETENCION.aviso;
  $("altoTexto").replaceChildren(); agregar($("altoTexto"),
    el("p", {class: "motivo", text: d.motivo}),
    d.detalle ? el("p", {text: d.detalle}) : null,
    el("p", {class: "nota", text: `${m.titulo || e.modulo} · ${e.sim ? "simulador" : "valija real"} · salidas apagadas.`
                                  + (e.archivo ? ` Resultado guardado en resultados\\${e.archivo}.` : "")}));
  if (!$("dlgAlto").open) $("dlgAlto").showModal();
  $("altoOk").focus();
}
function cartel() {
  const reloj = () => {   // el tiempo transcurrido se actualiza sin rehacer el cartel (y su botón Detener)
    const p = corriendo() && estado.paso || {};
    if (!p.dur_max_s || !$("barraT")) return;
    $("barraT").style.width = Math.min(100, 100 * (estado.transcurrido_s || 0) / p.dur_max_s) + "%";
    $("notaT").textContent = `${n(estado.transcurrido_s || 0, 0)} s de hasta ${n(p.dur_max_s, 0)} s`;
  };
  if (!cambiado("cartel", [actual.id, estado && {...estado, transcurrido_s: 0, vivo: 0}, plan, errorPlan, vista, vistaVigente])) return reloj();
  const c = $("cartel"); c.replaceChildren();
  if (corriendo()) {
    const p = estado.paso || {};
    const otro = estado.modulo !== actual.id ? (modulos.find(m => m.id === estado.modulo) || {}).titulo : null;
    agregar(c, el("h2", {text: otro ? `En curso: ${otro}` : "Prueba en curso"}),
      el("div", {class: "grande"}, el("span", {class: "pulso"}), el("span", {text: estado.deteniendo ? "Deteniendo…" : p.texto || "Preparando"}),
         el("span", {class: "modo" + (estado.sim ? "" : " real"), text: estado.sim ? "SIMULADOR" : "VALIJA REAL"})),
      p.detalle ? el("div", {class: "nota", text: p.detalle}) : null);
    if (p.dur_max_s) agregar(c, el("div", {class: "barra"}, el("div", {id: "barraT"})), el("div", {class: "nota", id: "notaT"}));
    reloj();
    agregar(c, el("div", {class: "acciones"}, boton(actual.manual && !otro ? "Apagar todo" : "Detener", "parar", detener, estado.deteniendo)));
    return;
  }
  if (vista && vista.veredicto) {
    const v = vista.veredicto;
    const [color, signo] = {APROBADA: ["var(--bien)", "✓"], INCOMPLETA: ["var(--aviso)", "!"], TERMINADA: ["var(--s1)", "■"]}[v] || ["var(--critico)", "✕"];
    const evaluadas = vista.filas.filter(f => f.estado !== "—"), fallas = vista.filas.filter(f => f.estado === "FALLA").length;
    agregar(c, el("h2", {text: vistaVigente ? "Resultado" : "Resultado de otros ajustes"}),
      el("div", {class: "grande"}, el("span", {class: "sello", style: `background:${color}`, text: signo}), el("span", {text: v}),
         el("span", {class: "modo" + (vista.sim ? "" : " real"), text: vista.sim ? "SIMULADOR" : "VALIJA REAL"})),
      el("div", {text: (evaluadas.length ? `${evaluadas.length - fallas} de ${evaluadas.length} pasos evaluados sin falla` : `${vista.filas.length} pasos`)
                       + (vista.sim ? ". Corrida simulada: no valida el relé." : ".")}),
      vista.detencion ? el("div", {class: vista.detencion.tipo === "error" ? "error" : "aviso"},
                           el("strong", {text: vista.detencion.motivo}), vista.detencion.detalle ? el("div", {class: "nota", text: vista.detencion.detalle}) : null)
                      : vista.error ? el("div", {class: "error", text: vista.error}) : null,
      vista.archivo ? el("div", {class: "nota", text: `Guardado en resultados\\${vista.archivo}`}) : null);
    return;
  }
  agregar(c, el("h2", {text: "Plan"}));
  if (!plan) { agregar(c, el("div", {text: errorPlan ? "Corregir los ajustes para ver el plan." : "Calculando…"})); return; }
  agregar(c, el("div", {class: "grande"}, el("span", {text: actual.manual ? hasta(plan) : `${plan.inyecciones} inyecciones · ${hasta(plan)}`})),
           el("div", {text: plan.resumen}));
  if (plan.formula) agregar(c, el("div", {class: "formula", text: plan.formula}));
  for (const t of plan.avisos) agregar(c, el("div", {class: "aviso", text: t}));
  if (plan.tabla) {
    const t = plan.tabla;
    agregar(c, el("div", {class: "tabla"}, el("table", {class: "plan"},
      el("thead", {}, el("tr", {}, ...t.columnas.map(h => el("th", {text: h})))),
      el("tbody", {}, ...t.filas.map((f, k) => el("tr", {class: (t.resaltadas || [])[k] ? "resaltada" : null}, ...f.map(x => el("td", {text: x}))))))));
  }
}
function tabla() {
  const filas = vista ? vista.filas : [];
  if (!cambiado("tabla", [filas, vistaVigente, corriendoAca()])) return;
  $("tabla").hidden = !filas.length;
  const nota = $("notaRes");
  nota.textContent = !filas.length ? (corriendoAca() ? "Esperando el primer resultado…" : "Todavía no se corrió esta prueba con estos ajustes.")
                                   : vistaVigente ? "" : "Estos resultados son de otros ajustes que los del formulario.";
  nota.hidden = !nota.textContent;
  const cuerpo = $("tabla").tBodies[0]; cuerpo.replaceChildren();
  for (const f of filas) {
    const color = f.estado === "OK" ? "var(--bien)" : f.estado === "FALLA" ? "var(--critico)" : "var(--tenue)";
    const paso = el("td", {text: f.paso}, f.nota ? el("div", {class: "nota", text: f.nota}) : null);
    cuerpo.append(el("tr", {}, el("td", {text: f.grupo}), paso, el("td", {text: f.esperado}), el("td", {text: f.medido}),
      el("td", {}, el("span", {class: "est"}, el("span", {class: "punto", style: `background:${color}`}), el("span", {text: f.estado === "—" ? "sin evaluar" : f.estado})))));
  }
}
function vivo() {
  const ver = actual.manual && corriendoAca();
  $("tarjetaVivo").hidden = !ver;
  if (!ver) return;
  const v = estado.vivo || {};
  const bis = (v.binarias || []).map((on, k) => el("span", {class: "lampara" + (on ? " on" : "")}, el("i"), `BI${k + 1}`));
  $("vivo").replaceChildren(); agregar($("vivo"),
    el("div", {class: "grande", text: `${n(v.transcurrido_s || 0, 1)} s encendidas`}),
    el("div", {class: "lamparas"}, ...bis),
    v.sobrecarga && v.sobrecarga.length ? el("div", {class: "error", text: "Sobrecarga en " + v.sobrecarga.join(", ")}) : null,
    v.aviso ? el("div", {class: "nota", text: v.aviso}) : null);
}
// Escalas del diagrama fasorial: vacío = automática. Se recuerdan en este navegador.
function escalas() {
  const v = x => { const n = parseFloat(x); return n > 0 ? n : null; };
  return {escalaV: v($("escalaV").value), escalaI: v($("escalaI").value)};
}
function prepararEscalas() {
  for (const [id, lista] of [["escalaV", Figuras.ESCALAS.v], ["escalaI", Figuras.ESCALAS.i]]) {
    $("lista" + id[0].toUpperCase() + id.slice(1)).replaceChildren(...lista.map(x => el("option", {value: String(x)})));
    $(id).value = leerLocal(id) || "";
    $(id).addEventListener("input", () => { guardarLocal(id, $(id).value); figura(); });
  }
  $("escalaAuto").addEventListener("click", () => {
    for (const id of ["escalaV", "escalaI"]) { $(id).value = ""; guardarLocal(id, ""); }
    figura();
  });
}
function figura() {
  const fig = (vista && vista.figura && vistaVigente) ? vista.figura : plan ? plan.figura : null;
  $("controlesFig").hidden = !(fig && fig.tipo === "fasores");
  if (!cambiado("figura", [fig, vista && vistaVigente ? vista.filas : [], escalas()])) return;
  $("tituloFigura").textContent = !fig ? "Figura" : fig.tipo === "tiempo" ? "Línea de tiempo" : fig.tipo === "fasores" ? "Fasores a inyectar" : "Característica";
  Figuras.dibujar($("graf"), $("globo"), $("leyenda"), fig, vista && vistaVigente ? vista.filas : [], escalas());
}
function pintar() {
  if (!actual) return;
  acciones(); cartel(); vivo(); figura(); tabla();
  $("chipEstado").textContent = corriendo() ? (estado.deteniendo ? "deteniendo" : "prueba en curso") : "en reposo";
}

// ---------------------------------------------------------------- historial y estado
async function historial() {
  const id = actual.id;
  const h = await api("/api/historial?modulo=" + encodeURIComponent(id));
  if (id !== actual.id) return;
  const caja = $("historial");
  if (!h.length) { caja.replaceChildren(el("p", {class: "nota", text: "Sin pruebas guardadas."})); return; }
  caja.replaceChildren(...h.map(r => {
    const color = {APROBADA: "var(--bien)", INCOMPLETA: "var(--aviso)", TERMINADA: "var(--s1)"}[r.veredicto] || "var(--critico)";
    const b = el("button", {type: "button"}, el("span", {class: "est"}, el("span", {class: "punto", style: `background:${color}`}), el("span", {text: r.veredicto})),
                 el("span", {text: `${r.rele}${r.simulada ? " · simulada" : " · valija"}`}),
                 el("span", {class: "nota", text: (r.fecha || "").replace("T", " ")}));
    b.addEventListener("click", async () => {
      const d = await api("/api/resultado/" + encodeURIComponent(r.archivo));
      poner(d.ajustes || {});
      vista = {filas: d.resultados || [], veredicto: d.veredicto, error: d.error, sim: d.simulada, archivo: r.archivo, figura: d.figura,
               detencion: d.detencion};
      vistaVigente = true;
      await calcular();
      window.scrollTo({top: 0});
    });
    return b;
  }));
}
async function sondear() {
  clearTimeout(reloj);
  const antes = corriendoAca(), habia = corriendo();
  try {
    estado = await api("/api/estado");
    if (habia && !estado.corriendo) mostrarDetencion(estado);
    if (estado.modulo === actual.id && (estado.corriendo || antes)) {
      vista = deEstado(estado); vistaVigente = true;
      if (antes && !estado.corriendo) historial();
    }
    menu(); pintar();
  } catch (e) { $("chipEstado").textContent = "sin conexión con interfaz.py"; }
  reloj = setTimeout(sondear, corriendo() ? 400 : 2500);
}

async function inicio() {
  const d = await api("/api/modulos");
  modulos = d.modulos;
  $("chipBridge").textContent = `cmc_bridge ${d.bridge} · backend ${d.backend}`;
  estado = await api("/api/estado");
  const id = corriendo() ? estado.modulo : leerLocal("modulo");
  prepararEscalas();
  $("formulario").addEventListener("input", cambio);
  $("formulario").addEventListener("change", cambio);
  $("rele").addEventListener("input", () => { vistaVigente = false; });
  $("cargar").addEventListener("change", async () => {
    const nombre = $("cargar").value;
    poner(nombre ? await api(`/api/ajustes/${encodeURIComponent(actual.id)}/${encodeURIComponent(nombre)}`) : actual.defectos);
    cambio();
  });
  $("dlgNo").addEventListener("click", () => $("dlg").close());
  $("dlgOk").addEventListener("click", () => { $("dlg").close(); iniciar(false); });
  $("altoOk").addEventListener("click", () => $("dlgAlto").close());
  elegir(modulos.some(m => m.id === id) ? id : "sobrecorriente");
  sondear();
}
inicio();
