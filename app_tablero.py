"""Tablero interactivo de consulta local (Streamlit).

Uso:
    streamlit run app_tablero.py
Se abre en el navegador (http://localhost:8501). Solo lee tablas agregadas de
salidas/tablas/: no muestra identificadores de camiones, coordenadas ni horas exactas.
"""
import altair as alt
import pandas as pd
import streamlit as st

import config

st.set_page_config(page_title="Conducción riesgosa por 1.000 km", page_icon="🚚", layout="wide")

NOMBRE_VAR = {"fleet_test_id": "Flota", "axle_class": "Configuración de ejes",
              "dia_semana": "Día de la semana", "franja": "Franja horaria"}
NOMBRE_TIPO = {"frenada": "Frenada brusca", "aceleracion": "Aceleración brusca",
               "velocidad": "Velocidad superior al umbral"}
NOMBRE_ESC = {"principal": "Principal", "alternativa": "Alternativa predefinida",
              "mas10": "Umbral +10 %", "ventana_0.5s": "Ventana de 0,5 s", "ventana_2s": "Ventana de 2 s",
              "sin_union": "Sin unir episodios", "union_1s": "Unión a 1 s", "union_5s": "Unión a 5 s"}
ORDEN = {"dia_semana": list(config.DIAS.values()), "franja": list(config.NOMBRES_FRANJA.values())}

# Colores: azul de serie, rojo de estado para "Priorizado" (siempre con etiqueta), escala divergente
AZUL, ROJO, GRIS, TINTA, TINTA2 = "#257de0", "#dc3c3d", "#efefef", "#191919", "#666666"
ESTADOS = ["Priorizado", "No priorizado"]
COLOR_ESTADO = alt.Scale(domain=ESTADOS, range=[ROJO, AZUL])

LOCALE_ES = {"number": {"decimal": ",", "thousands": ".", "grouping": [3], "currency": ["$", ""]}}
ETAPAS = {"clave_duplicada": "Clave de recorrido duplicada", "sin_vinculo_flota": "Sin vínculo con la flota",
          "distancia_1km_o_menos": "Distancia de 1 km o menos",
          "perdida_senal_ausente_o_fuera_de_rango": "Pérdida de señal ausente o fuera de rango",
          "perdida_senal_mayor_10": "Pérdida de señal mayor al 10 %",
          "sin_perfil_accesible": "Sin perfil de velocidad", "elegibles": "Elegibles"}
COLS_COBERTURA = {"fleet_test_id": "Flota", "axle_class": "Clase de ejes", "camiones": "Camiones",
                  "recorridos_total": "Recorridos", "km_total": "Km totales",
                  "recorridos_elegibles": "Recorridos elegibles", "camiones_elegibles": "Camiones elegibles",
                  "km_elegibles": "Km elegibles", "perdida_senal_media": "Pérdida de señal media (%)",
                  "desde": "Desde", "hasta": "Hasta", "pct_km_elegible": "Km elegibles (%)",
                  "etapa": "Etapa", "recorridos": "Recorridos", "km": "Km"}

st.markdown("""
<style>
.block-container {padding-top: 1.6rem;}
.cabecera {background: linear-gradient(90deg, #12355b 0%, #257de0 100%); color: #fff;
           padding: 1.1rem 1.4rem; border-radius: 14px; margin-bottom: 1rem;}
.cabecera h1 {color: #fff; font-size: 1.65rem; margin: 0; padding: 0;}
.cabecera p {color: #dbe8f7; margin: .25rem 0 0 0; font-size: .95rem;}
.kpi {background: #fff; border: 1px solid #e6e9ef; border-left: 5px solid #257de0; border-radius: 12px;
      padding: .75rem 1rem; min-height: 112px; box-shadow: 0 1px 3px rgba(18,53,91,.06);}
.kpi.alerta {border-left-color: #dc3c3d;}
.kpi .et {color: #666; font-size: .8rem; text-transform: uppercase; letter-spacing: .03em;}
.kpi .va {color: #191919; font-size: 1.6rem; font-weight: 700; line-height: 1.25;}
.kpi .su {color: #666; font-size: .82rem;}
.chip {display: inline-block; background: #fdecec; color: #a52a2b; border-radius: 999px;
       padding: .1rem .55rem; margin: .1rem .2rem 0 0; font-size: .8rem; font-weight: 600;}
</style>""", unsafe_allow_html=True)


def carpeta_resultados(modo):
    """salidas/tablas/<modo> si se ejecutó el procesamiento; si no, resultados/<modo> del repositorio."""
    local = config.SALIDAS / "tablas" / modo
    return local if (local / "tasas_por_grupo.csv").exists() else config.BASE / "resultados" / modo


def carpeta_inventario():
    local = config.SALIDAS / "tablas"
    return local if (local / "cobertura_flota.csv").exists() else config.BASE / "resultados" / "inventario"


@st.cache_data
def cargar(modo):
    base = carpeta_resultados(modo)
    return (pd.read_csv(base / "tasas_por_grupo.csv"), pd.read_csv(base / "prioridades.csv"),
            pd.read_csv(base / "sensibilidad.csv"))


def es(x, dec=0):
    """Número con formato colombiano: punto de miles y coma decimal."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    return f"{x:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def etiqueta(var, g):
    if var == "fleet_test_id":
        return f"Flota {int(float(g))}"
    if var == "axle_class":
        return f"Clase {int(float(g))}"
    return str(g)


def orden_grupos(var, grupos):
    if var in ORDEN:
        return [etiqueta(var, g) for g in ORDEN[var] if g in set(grupos)]
    return [etiqueta(var, g) for g in sorted(set(grupos), key=float)]


def priorizados_de(var, tipo, esc, pct):
    p = prio[(prio.variable == var) & (prio.tipo == tipo) & (prio.escenario == esc) & (prio.percentil == pct)]
    if not len(p):
        return float("nan"), set()
    lista = p["priorizados"].iloc[0]
    return p["corte"].iloc[0], (set(str(lista).split("; ")) if isinstance(lista, str) and lista else set())


def datos_grupo(var, tipo, esc, pct):
    d = tasas[(tasas.variable == var) & (tasas.tipo == tipo) & (tasas.escenario == esc)].copy()
    corte, prios = priorizados_de(var, tipo, esc, pct)
    d["Grupo"] = [etiqueta(var, g) for g in d.grupo]
    d["protegido"] = d["camiones"] < config.MIN_CAMIONES_GRUPO
    d["Estado"] = ["Priorizado" if str(g) in prios else "No priorizado" for g in d.grupo.astype(str)]
    return d, corte, prios


def kpi(col, etiqueta_, valor, sub="", alerta=False):
    col.markdown(f'<div class="kpi{" alerta" if alerta else ""}"><div class="et">{etiqueta_}</div>'
                 f'<div class="va">{valor}</div><div class="su">{sub}</div></div>', unsafe_allow_html=True)


def grafico_barras(d, var, corte, pct, medida="tasa_1000km", titulo_y="Episodios por 1.000 km",
                   alto=340, etiquetas=True, dec=1):
    """Barras por grupo con resaltado al pasar el cursor, valor encima y línea del percentil."""
    hover = alt.selection_point(on="pointerover", fields=["Grupo"], clear="pointerout")
    orden = orden_grupos(var, d.grupo)
    base = alt.Chart(d).encode(x=alt.X("Grupo:N", sort=orden, title=None, axis=alt.Axis(labelAngle=0)))
    barras = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        y=alt.Y(f"{medida}:Q", title=titulo_y, axis=alt.Axis(gridColor="#eeeeee", domain=False)),
        color=alt.Color("Estado:N", scale=COLOR_ESTADO, legend=alt.Legend(title=None, orient="top")),
        opacity=alt.condition(hover, alt.value(1), alt.value(0.45)),
        tooltip=[alt.Tooltip("Grupo:N"), alt.Tooltip(f"{medida}:Q", format=f",.{dec}f", title=titulo_y),
                 alt.Tooltip("km:Q", format=",.0f", title="Km válidos"),
                 alt.Tooltip("eventos:Q", format=",.0f", title="Episodios"),
                 alt.Tooltip("camiones:Q", title="Camiones"), alt.Tooltip("Estado:N")],
    ).add_params(hover)
    capas = [barras]
    if pd.notna(corte):
        capas.append(alt.Chart(pd.DataFrame({"y": [corte]})).mark_rule(
            strokeDash=[6, 4], color=TINTA, strokeWidth=1.5, opacity=0.8).encode(y="y:Q"))
    if etiquetas:
        # El valor va dentro de la barra (blanco); si la barra es muy baja, encima (gris)
        tope = d[medida].max()
        dentro = alt.datum[medida] >= 0.15 * tope
        texto = alt.Text(f"{medida}:Q", format=f",.{dec}f")
        capas.append(base.mark_text(baseline="top", dy=6, fontSize=12, fontWeight="bold", color="#ffffff")
                     .encode(y=f"{medida}:Q", text=texto).transform_filter(dentro))
        capas.append(base.mark_text(baseline="bottom", dy=-4, fontSize=12, color=TINTA2)
                     .encode(y=f"{medida}:Q", text=texto).transform_filter(~dentro))
    return alt.layer(*capas).properties(height=alto)


def titulo_corte(texto, corte, pct):
    extra = (f' <span style="color:#666;font-weight:400">· - - - corte P{pct}: {es(corte, 1)}</span>'
             if pd.notna(corte) else "")
    st.markdown(f"**{texto}**{extra}", unsafe_allow_html=True)


def mostrar(graf):
    st.altair_chart(graf.configure(locale=LOCALE_ES).configure_view(stroke=None)
                    .configure_axis(labelColor=TINTA2, titleColor=TINTA2, labelFontSize=12),
                    width="stretch")


modos = [m for m in ("censo", "piloto") if (carpeta_resultados(m) / "tasas_por_grupo.csv").exists()]
if not modos:
    st.error("No hay resultados. Ejecute primero los pasos 1 a 4 (ver README).")
    st.stop()

with st.sidebar:
    st.header("Consulta")
    modo = st.radio("Resultados", modos, format_func=str.capitalize, horizontal=True)
    tasas, prio, sens = cargar(modo)
    tipo = st.radio("Tipo de evento", list(NOMBRE_TIPO), format_func=NOMBRE_TIPO.get)
    var = st.radio("Comparar por", list(NOMBRE_VAR), format_func=NOMBRE_VAR.get)
    escenarios = [e for e in NOMBRE_ESC if ((tasas.escenario == e) & (tasas.tipo == tipo)).any()]
    esc = st.selectbox("Regla de detección", escenarios, format_func=NOMBRE_ESC.get)
    pct = st.select_slider("Percentil de priorización", options=[70, 75, 80], value=75)
    st.caption(f"Se priorizan los grupos con al menos {es(config.MIN_KM_GRUPO)} km y "
               f"{config.MIN_CAMIONES_GRUPO} camiones cuya tasa supera estrictamente el percentil.")

sel, corte, priorizados = datos_grupo(var, tipo, esc, pct)
visibles = sel[~sel.protegido]

st.markdown(f'<div class="cabecera"><h1>🚚 Eventos de conducción riesgosa por 1.000 km</h1>'
            f'<p>DT-CARGO · {NOMBRE_TIPO[tipo]} · por {NOMBRE_VAR[var].lower()} · regla {NOMBRE_ESC[esc].lower()}'
            f' · resultados del {modo}</p></div>', unsafe_allow_html=True)

km, ev = sel.km.sum(), sel.eventos.sum()
c1, c2, c3, c4, c5 = st.columns(5)
kpi(c1, "Kilómetros válidos", es(km), f"{es(sel.horas.sum())} horas de conducción")
kpi(c2, "Episodios", es(ev), NOMBRE_TIPO[tipo].lower())
# El tiempo sobre 80 km/h se mide sin unir episodios: la unión sumaría las pausas breves entre ellos
su = tasas[(tasas.variable == var) & (tasas.tipo == "velocidad") & (tasas.escenario == "sin_union")]
sub_tasa = (f"{es(100 * su.duracion_eventos_s.sum() / (3600 * su.horas.sum()), 1)} % del tiempo > 80 km/h"
            if tipo == "velocidad" and len(su) and su.horas.sum() else "todas las flotas juntas")
kpi(c3, "Tasa conjunta", es(1000 * ev / km, 1) if km else "—", sub_tasa)
kpi(c4, f"Corte P{pct}", es(corte, 1) if pd.notna(corte) else "sin corte", "episodios por 1.000 km")
chips = "".join(f'<span class="chip">{etiqueta(var, g)}</span>'
                for g in sorted(priorizados, key=lambda g: orden_grupos(var, sel.grupo).index(etiqueta(var, g))
                                if etiqueta(var, g) in orden_grupos(var, sel.grupo) else 99))
kpi(c5, "Grupos priorizados", str(len(priorizados)), chips or "ninguno supera el corte", alerta=bool(priorizados))
st.write("")

tab1, tab2, tab3, tab4 = st.tabs(["📊 Tasas por grupo", "🧭 Los tres eventos", "🎚️ Sensibilidad de la regla",
                                  "🗂️ Cobertura y método"])

with tab1:
    if visibles.empty:
        st.info("Ningún grupo tiene al menos 3 camiones: las tasas por grupo se protegen y no se grafican.")
    else:
        izq, der = st.columns([3, 2])
        with izq:
            titulo_corte(f"{NOMBRE_TIPO[tipo]} por {NOMBRE_VAR[var].lower()}", corte, pct)
            mostrar(grafico_barras(visibles, var, corte, pct))
        with der:
            st.markdown("**Variación entre camiones** · mediana y rango intercuartílico")
            orden = orden_grupos(var, visibles.grupo)
            b = alt.Chart(visibles).encode(y=alt.Y("Grupo:N", sort=orden, title=None))
            rango = b.mark_rule(strokeWidth=3, color="#9fc3ee").encode(
                x=alt.X("q1_tasa_camion:Q", title="Episodios por 1.000 km por camión",
                        axis=alt.Axis(gridColor="#eeeeee", domain=False)), x2="q3_tasa_camion:Q")
            punto = b.mark_point(filled=True, size=110, color=AZUL, stroke="#fff", strokeWidth=2).encode(
                x="mediana_tasa_camion:Q",
                tooltip=[alt.Tooltip("Grupo:N"), alt.Tooltip("mediana_tasa_camion:Q", format=",.1f", title="Mediana"),
                         alt.Tooltip("q1_tasa_camion:Q", format=",.1f", title="Q1"),
                         alt.Tooltip("q3_tasa_camion:Q", format=",.1f", title="Q3"),
                         alt.Tooltip("camiones:Q", title="Camiones")])
            mostrar((rango + punto).properties(height=340))
        st.caption("Pase el cursor por una barra para resaltarla y ver el detalle. La línea punteada es el corte "
                   "del percentil; en rojo, los grupos que lo superan. A la derecha, cada punto es la mediana de los "
                   "camiones del grupo y la línea va del primer al tercer cuartil.")
    tabla = pd.DataFrame({
        "Grupo": sel["Grupo"], "Camiones": sel["camiones"],
        "Km válidos": [es(v) for v in sel.km], "Episodios": [es(v) for v in sel.eventos],
        "Tasa por 1.000 km": [es(v, 2) if not pr else "" for v, pr in zip(sel.tasa_1000km, sel.protegido)],
        "Mediana por camión": [es(v, 2) if not pr else "" for v, pr in zip(sel.mediana_tasa_camion, sel.protegido)],
        "RIC por camión": [f"{es(a, 2)}–{es(b, 2)}" if not pr else "" for a, b, pr in
                           zip(sel.q1_tasa_camion, sel.q3_tasa_camion, sel.protegido)],
        "% del tiempo en episodios": [es(v, 1) if not pr else "" for v, pr in zip(sel.pct_tiempo_en_evento, sel.protegido)],
        "Prioridad": ["Revisar" if e == "Priorizado" else "" for e in sel.Estado],
        "Nota": ["Desglose protegido (menos de 3 camiones)" if pr else
                 ("Exposición insuficiente" if not e else "") for pr, e in zip(sel.protegido, sel.elegible_prioridad)],
    })
    with st.expander("Ver la tabla de datos", expanded=False):
        st.dataframe(tabla, hide_index=True, width="stretch")
    otros = prio[(prio.variable == var) & (prio.tipo == tipo) & (prio.escenario == esc) & (prio.percentil != 75)]
    if pct == 75 and len(otros):
        st.caption(" · ".join(
            f"Con P{r.percentil}: entran {r.entran_vs_P75 if isinstance(r.entran_vs_P75, str) and r.entran_vs_P75 else 'ninguno'}, "
            f"salen {r.salen_vs_P75 if isinstance(r.salen_vs_P75, str) and r.salen_vs_P75 else 'ninguno'}"
            for r in otros.itertuples()))

with tab2:
    st.markdown(f"Los tres tipos de evento por {NOMBRE_VAR[var].lower()}, con la regla principal y el corte P{pct}. "
                "Cada gráfico tiene su propia escala. El tiempo sobre 80 km/h se mide sin unir episodios.")
    paneles = [(t, "tasa_1000km", "Episodios por 1.000 km", NOMBRE_TIPO[t]) for t in NOMBRE_TIPO]
    paneles.append(("velocidad", "pct_tiempo_en_evento", "% del tiempo", "Tiempo sobre 80 km/h (%)"))
    for fila in (paneles[:2], paneles[2:]):
        cols = st.columns(2)
        for col, (t, medida, titulo_y, titulo) in zip(cols, fila):
            if medida == "pct_tiempo_en_evento" and ((tasas.escenario == "sin_union") & (tasas.tipo == t)).any():
                d, _, _ = datos_grupo(var, t, "sin_union", pct)   # tiempo sobre 80 km/h sin unir episodios
                _, ct, prios_p = datos_grupo(var, t, "principal", pct)
                d["Estado"] = ["Priorizado" if str(g) in prios_p else "No priorizado" for g in d.grupo.astype(str)]
            else:
                d, ct, _ = datos_grupo(var, t, "principal", pct)
            d = d[~d.protegido]
            with col:
                titulo_corte(titulo, ct if medida == "tasa_1000km" else float("nan"), pct)
                if d.empty:
                    st.info("Sin grupos con al menos 3 camiones.")
                else:
                    mostrar(grafico_barras(d, var, ct if medida == "tasa_1000km" else float("nan"), pct,
                                           medida=medida, titulo_y=titulo_y, alto=250))

with tab3:
    s = tasas[(tasas.variable == var) & (tasas.tipo == tipo) & (tasas.camiones >= config.MIN_CAMIONES_GRUPO)].copy()
    if s.empty:
        st.info("Sin grupos con al menos 3 camiones para comparar.")
    else:
        s["Grupo"] = [etiqueta(var, g) for g in s.grupo]
        s["Regla"] = s.escenario.map(NOMBRE_ESC)
        ref = s[s.escenario == "principal"].set_index("grupo")["tasa_1000km"]
        s["cambio"] = [100 * (v / ref[g] - 1) if g in ref and ref[g] else 0 for g, v in zip(s.grupo, s.tasa_1000km)]
        marca = {e: priorizados_de(var, tipo, e, pct)[1] for e in s.escenario.unique()}
        s["prio"] = [str(g) in marca[e] for g, e in zip(s.grupo.astype(str), s.escenario)]
        s["texto"] = [es(v, 1) + (" ●" if p else "") for v, p in zip(s.tasa_1000km, s.prio)]
        s["Estado"] = ["Priorizado" if p else "No priorizado" for p in s.prio]
        orden_reglas = [NOMBRE_ESC[e] for e in NOMBRE_ESC if e in set(s.escenario)]
        st.markdown(f"**{NOMBRE_TIPO[tipo]}: tasa con cada regla y cambio frente a la principal**")
        b = alt.Chart(s).encode(x=alt.X("Grupo:N", sort=orden_grupos(var, s.grupo), title=None,
                                        axis=alt.Axis(orient="top", labelAngle=0)),
                                y=alt.Y("Regla:N", sort=orden_reglas, title=None, axis=alt.Axis(labelLimit=220)))
        celdas = b.mark_rect(cornerRadius=4, stroke="#fff", strokeWidth=2).encode(
            color=alt.Color("cambio:Q", title="Cambio vs. principal (%)",
                            scale=alt.Scale(domain=[-100, 0, 100], range=[AZUL, GRIS, "#ec4647"], clamp=True),
                            legend=alt.Legend(orient="bottom", gradientLength=260)),
            tooltip=[alt.Tooltip("Grupo:N"), alt.Tooltip("Regla:N"),
                     alt.Tooltip("tasa_1000km:Q", format=",.1f", title="Tasa por 1.000 km"),
                     alt.Tooltip("cambio:Q", format="+,.0f", title="Cambio (%)"), alt.Tooltip("Estado:N")])
        texto = b.mark_text(fontSize=13).encode(
            text="texto:N",
            color=alt.condition("abs(datum.cambio) > 60", alt.value("#ffffff"), alt.value(TINTA)))
        mostrar((celdas + texto).properties(height=50 * len(orden_reglas) + 30))
        st.caption(f"● grupo priorizado con esa regla (P{pct}). Azul: la regla cuenta menos episodios que la principal; "
                   "rojo: cuenta más. Se cambia un parámetro por vez; si un grupo pierde o gana el ● al cambiar la regla, "
                   "esa prioridad depende de la decisión metodológica.")

with tab4:
    base = carpeta_inventario()
    izq, der = st.columns(2)
    if (base / "cobertura_flota.csv").exists():
        cf = pd.read_csv(base / "cobertura_flota.csv")
        cf["Grupo"] = [etiqueta("fleet_test_id", g) for g in cf.fleet_test_id]
        with izq:
            st.markdown("**Kilómetros elegibles por flota**")
            barras = alt.Chart(cf).mark_bar(cornerRadiusEnd=4, color=AZUL).encode(
                y=alt.Y("Grupo:N", title=None),
                x=alt.X("km_elegibles:Q", title="Km elegibles", axis=alt.Axis(gridColor="#eeeeee", domain=False),
                        scale=alt.Scale(domain=[0, cf.km_elegibles.max() * 1.15])),
                tooltip=[alt.Tooltip("Grupo:N"), alt.Tooltip("km_elegibles:Q", format=",.0f", title="Km elegibles"),
                         alt.Tooltip("recorridos_elegibles:Q", format=",.0f", title="Recorridos elegibles"),
                         alt.Tooltip("camiones_elegibles:Q", title="Camiones")])
            valores = alt.Chart(cf).mark_text(align="left", dx=4, color=TINTA2).encode(
                y="Grupo:N", x="km_elegibles:Q", text=alt.Text("km_elegibles:Q", format=",.0f"))
            mostrar((barras + valores).properties(height=220))
    if (base / "exclusiones_por_etapa.csv").exists():
        ex = pd.read_csv(base / "exclusiones_por_etapa.csv")
        ex = ex[ex.recorridos > 0].copy()
        ex["Etapa"] = ex["etapa"].map(ETAPAS).fillna(ex["etapa"])
        ex["Estado"] = ["Elegibles" if e == "elegibles" else "Excluidos" for e in ex.etapa]
        with der:
            st.markdown("**Recorridos por etapa de elegibilidad**")
            eje_y = alt.Y("Etapa:N", sort=list(ex.Etapa), title=None, axis=alt.Axis(labelLimit=260))
            barras = alt.Chart(ex).mark_bar(cornerRadiusEnd=4).encode(
                y=eje_y,
                x=alt.X("recorridos:Q", title="Recorridos", axis=alt.Axis(gridColor="#eeeeee", domain=False),
                        scale=alt.Scale(domain=[0, ex.recorridos.max() * 1.12])),
                color=alt.Color("Estado:N", scale=alt.Scale(domain=["Excluidos", "Elegibles"], range=["#b8c2cc", AZUL]),
                                legend=alt.Legend(title=None, orient="top")),
                tooltip=[alt.Tooltip("Etapa:N"), alt.Tooltip("recorridos:Q", format=",.0f", title="Recorridos"),
                         alt.Tooltip("km:Q", format=",.0f", title="Km")])
            valores = alt.Chart(ex).mark_text(align="left", dx=4, color=TINTA2).encode(
                y=eje_y, x="recorridos:Q", text=alt.Text("recorridos:Q", format=",.0f"))
            mostrar((barras + valores).properties(height=220))
    for nombre, titulo in (("cobertura_flota.csv", "Cobertura por flota"),
                           ("cobertura_clase_ejes.csv", "Cobertura por configuración de ejes"),
                           ("exclusiones_por_etapa.csv", "Exclusiones por etapa")):
        if (base / nombre).exists():
            with st.expander(titulo):
                df = pd.read_csv(base / nombre)
                if "axle_class" in df:
                    df["axle_class"] = df["axle_class"].astype(str)   # texto: admite la fila "9 y 97 (agrupadas)"
                if "axle_class" in df and "camiones" in df and (df.camiones < config.MIN_CAMIONES_GRUPO).any():
                    # Las clases con menos de 3 camiones se muestran agrupadas
                    peq = df[df.camiones < config.MIN_CAMIONES_GRUPO]
                    fila = {c: peq[c].sum() for c in ("camiones", "recorridos_total", "km_total", "recorridos_elegibles",
                                                     "camiones_elegibles", "km_elegibles") if c in df}
                    fila["axle_class"] = " y ".join(str(x) for x in peq.axle_class) + " (agrupadas)"
                    if "pct_km_elegible" in df:
                        fila["pct_km_elegible"] = 100 * fila["km_elegibles"] / fila["km_total"]
                    df = pd.concat([df[df.camiones >= config.MIN_CAMIONES_GRUPO], pd.DataFrame([fila])], ignore_index=True)
                    df = df.drop(columns=[c for c in ("desde", "hasta", "perdida_senal_media") if c in df])
                if "etapa" in df:
                    df["etapa"] = df["etapa"].map(ETAPAS).fillna(df["etapa"])
                if "perdida_senal_media" in df:
                    df["perdida_senal_media"] = df["perdida_senal_media"] * 100
                for c in df.columns:
                    if c in ("fleet_test_id", "axle_class", "etapa", "desde", "hasta"):
                        continue
                    if pd.api.types.is_numeric_dtype(df[c]):
                        dec = 1 if c in ("perdida_senal_media", "pct_km_elegible") else 0
                        df[c] = [es(v, dec) for v in df[c]]
                for c in ("desde", "hasta"):
                    if c in df:
                        df[c] = df[c].astype(str).str[:10]
                st.dataframe(df.rename(columns=COLS_COBERTURA), hide_index=True, width="stretch")
    with st.expander("Reglas aplicadas", expanded=True):
        reglas = pd.DataFrame(config.ESCENARIOS, columns=["Escenario", "Tipo", "Umbral", "Ventana (s)",
                                                          "Incluye igualdad", "Unión (s)"])
        reglas["Escenario"] = reglas["Escenario"].map(NOMBRE_ESC)
        reglas["Tipo"] = reglas["Tipo"].map(NOMBRE_TIPO)
        reglas["Umbral"] = [f"{es(u, 2)} km/h" if t == NOMBRE_TIPO["velocidad"] else f"{es(u, 4)} m/s²"
                            for u, t in zip(reglas["Umbral"], reglas["Tipo"])]
        reglas["Ventana (s)"] = [es(v, 1) if pd.notna(v) else "—" for v in reglas["Ventana (s)"]]
        reglas["Incluye igualdad"] = reglas["Incluye igualdad"].map({True: "Sí", False: "No"})
        reglas["Unión (s)"] = [es(v, 0) if v else "Sin unión" for v in reglas["Unión (s)"]]
        st.dataframe(reglas, hide_index=True, width="stretch")

st.divider()
st.caption(config.AVISO_ODBL + " Las tasas describen únicamente las flotas estudiadas; "
           "no identifican infracciones ni responsabilidades individuales.")
