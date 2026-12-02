import json
import uuid
from pathlib import Path

from dotenv import dotenv_values
import streamlit as st

from chatbot.agente import (
    AgenteDuocUC,
    ErrorAgente,
    ErrorConfiguracion,
    construir_agente,
    crear_llm,
)
from chatbot.ajustes import (
    EMBEDDINGS_MODEL,
    FRAGMENTOS_POR_DEFECTO,
    GUARDRAIL_INYECCION,
    GUARDRAIL_PII,
    GUARDRAIL_RESPALDO,
    LLM_API_KEY,
    LLM_BASE_URL,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_REASONING_EFFORT,
    LLM_THINKING_LEVEL,
    MEMORIA_MAX_TURNOS,
    PROYECTO_RAIZ,
    UMBRAL_RELEVANCIA,
    nombre_proveedor,
)
from chatbot.conocimiento import estado_indice_rapido, informacion_indice
from chatbot.memoria import MemoriaConversacional

st.set_page_config(
    page_title="Duqui · Agente Estudiantil Duoc UC",
    page_icon="🎓",
    layout="centered",
    initial_sidebar_state="expanded",
)

ESTILOS = """
<style>
    #MainMenu, footer, [data-testid="stHeader"] {visibility: hidden;}

    .block-container {padding-top: 1.3rem; max-width: 900px;}

    .dq-encabezado {
        display: flex; align-items: center; gap: 18px;
        padding: 22px 26px; border-radius: 18px;
        background: linear-gradient(135deg, #00205b 0%, #0033a0 55%, #0b57d0 100%);
        color: #ffffff; margin-bottom: 8px;
        box-shadow: 0 8px 24px rgba(0, 51, 160, 0.22);
    }
    .dq-encabezado .dq-icono {font-size: 2.5rem; line-height: 1;}
    .dq-encabezado h1 {font-size: 1.5rem; margin: 0; color: #ffffff; font-weight: 700;}
    .dq-encabezado p {margin: 3px 0 0 0; font-size: 0.9rem; color: #d7e5ff;}

    .dq-chips {display: flex; flex-wrap: wrap; gap: 7px; margin: 2px 0 14px 0;}
    .dq-chip {
        display: inline-block; padding: 4px 11px; border-radius: 999px;
        background: #eaf1ff; color: #0033a0; border: 1px solid #cfe0ff;
        font-size: 0.72rem; font-weight: 600; letter-spacing: .2px;
    }
    .dq-chip.dq-demo {background: #fff3d6; color: #8a5a00; border-color: #f5d68a;}

    [data-testid="stChatMessage"] {border-radius: 14px; padding: 4px 6px;}

    section[data-testid="stSidebar"] {
        background: #f2f6ff; border-right: 1px solid #dbe5fb;
    }

    .dq-paso {
        border-left: 3px solid #0b57d0; padding: 2px 0 2px 12px;
        margin: 10px 0; font-size: 0.88rem;
    }
    .dq-paso .dq-titulo {font-weight: 700; color: #00205b;}
    .dq-paso .dq-detalle {color: #3c4a5f;}

    .dq-fuente {
        display: flex; justify-content: space-between; gap: 12px;
        padding: 7px 10px; margin: 4px 0; border-radius: 8px;
        background: #f7f9ff; border: 1px solid #e3ebfb; font-size: 0.82rem;
    }
    .dq-fuente .dq-seccion {font-weight: 600; color: #00205b;}
    .dq-fuente .dq-score {color: #0b57d0; font-variant-numeric: tabular-nums;}

    .dq-pie {
        text-align: center; color: #7a869c; font-size: 0.75rem;
        margin-top: 24px;
    }
</style>
"""
st.markdown(ESTILOS, unsafe_allow_html=True)

ICONOS_HERRAMIENTA = {
    "buscar_reglamentos": "🔎",
    "consultar_fecha_actual": "📅",
    "consultar_feriados": "🎉",
    "calcular_plazo": "⏳",
    "redactar_borrador": "📝",
    "listar_borradores": "📂",
    "leer_borrador": "📄",
}

SUGERENCIAS = [
    "¿Cuál es la asistencia mínima para aprobar?",
    "asta cuando puedo retirar un ramo",
    "Falté a una evaluación ayer por una gripe. ¿Cuál es el plazo para justificar y puedes redactar el borrador?",
    "¿Qué feriados quedan este año?",
]

PROVEEDORES_PRESET = {
    "OpenRouter": "https://openrouter.ai/api/v1",
    "Groq": "https://api.groq.com/openai/v1",
    "Google Gemini (nativo)": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "Personalizado": "",
}

PRECIO_DEEPSEEK_IN = 0.02 / 1_000_000
PRECIO_DEEPSEEK_OUT = 0.20 / 1_000_000


def _inicializar_estado() -> None:
    if "session_id" not in st.session_state:
        st.session_state.session_id = uuid.uuid4().hex
    if "mensajes" not in st.session_state:
        st.session_state.mensajes = []
    if "pregunta_pendiente" not in st.session_state:
        st.session_state.pregunta_pendiente = None
    if "llm_api_key" not in st.session_state:
        st.session_state.llm_api_key = LLM_API_KEY
    if "llm_base_url" not in st.session_state:
        st.session_state.llm_base_url = LLM_BASE_URL
    if "llm_model" not in st.session_state:
        st.session_state.llm_model = LLM_MODEL
    if "llm_reasoning_effort" not in st.session_state:
        st.session_state.llm_reasoning_effort = LLM_REASONING_EFFORT


def _recargar_desde_env() -> None:
    ruta_env = PROYECTO_RAIZ / ".env"
    valores = dotenv_values(ruta_env) if ruta_env.exists() else {}
    st.session_state.llm_api_key = (valores.get("LLM_API_KEY") or LLM_API_KEY).strip()
    st.session_state.llm_base_url = (valores.get("LLM_BASE_URL") or LLM_BASE_URL).strip()
    st.session_state.llm_model = (valores.get("LLM_MODEL") or LLM_MODEL).strip()
    st.session_state.llm_reasoning_effort = (
        valores.get("LLM_REASONING_EFFORT") or LLM_REASONING_EFFORT
    ).strip()
    cargar_agente_lc.clear()


@st.cache_resource(show_spinner=False)
def cargar_agente_lc(
    api_key: str,
    base_url: str,
    model: str,
    reasoning_effort: str,
    thinking_level: str,
):
    return construir_agente(
        api_key=api_key,
        base_url=base_url,
        model=model,
        max_tokens=LLM_MAX_TOKENS,
        reasoning_effort=reasoning_effort,
        thinking_level=thinking_level,
    )


@st.cache_resource(show_spinner=False)
def cargar_indice():
    return informacion_indice()


def obtener_memoria() -> MemoriaConversacional:
    if "memoria" not in st.session_state:
        st.session_state.memoria = MemoriaConversacional(
            max_turnos=MEMORIA_MAX_TURNOS, ruta=None
        )
    return st.session_state.memoria


def obtener_agente() -> AgenteDuocUC:
    api_key = st.session_state.get("llm_api_key", LLM_API_KEY)
    base_url = st.session_state.get("llm_base_url", LLM_BASE_URL)
    model = st.session_state.get("llm_model", LLM_MODEL)
    reasoning = st.session_state.get("llm_reasoning_effort", LLM_REASONING_EFFORT)

    with st.spinner("Cargando el agente…"):
        agente_lc = cargar_agente_lc(
            api_key=api_key,
            base_url=base_url,
            model=model,
            reasoning_effort=reasoning,
            thinking_level=LLM_THINKING_LEVEL,
        )
    return AgenteDuocUC(
        agente=agente_lc,
        memoria=obtener_memoria(),
        session_id=st.session_state.get("session_id"),
        origen="app",
        modelo=model,
        base_url=base_url,
    )


def _cargar_indice_silencioso(forzar_carga: bool = False) -> dict:
    if not forzar_carga:
        rapido = estado_indice_rapido()
        if rapido is not None:
            return rapido
    try:
        with st.spinner("Preparando el índice vectorial…"):
            return cargar_indice()
    except Exception as exc:  # noqa: BLE001
        return {"fragmentos": 0, "modelo": EMBEDDINGS_MODEL, "error": str(exc)}


def _estimar_costo_usd(metricas: dict, modelo: str) -> float | None:
    if "deepseek" not in (modelo or "").lower():
        return None
    tokens_in = int(metricas.get("tokens_prompt", 0) or 0)
    tokens_out = int(metricas.get("tokens_completion", 0) or 0)
    tokens_tot = int(metricas.get("tokens_total", 0) or 0)
    if tokens_in == 0 and tokens_out == 0 and tokens_tot > 0:
        return tokens_tot * (0.9 * PRECIO_DEEPSEEK_IN + 0.1 * PRECIO_DEEPSEEK_OUT)
    if tokens_in == 0 and tokens_out == 0:
        return None
    return tokens_in * PRECIO_DEEPSEEK_IN + tokens_out * PRECIO_DEEPSEEK_OUT


def _resumen_resultado(evento: dict) -> str:
    resultado = (evento.get("resultado") or "").strip()
    if evento.get("nombre") == "redactar_borrador":
        primera = next(
            (linea for linea in resultado.splitlines() if linea.startswith("Archivo:")),
            "Borrador generado.",
        )
        return primera
    if not resultado:
        return "Sin salida registrada."
    if len(resultado) > 600:
        return resultado[:600].rsplit(" ", 1)[0] + " […]"
    return resultado


def mostrar_avisos_seguridad(mensaje: dict) -> None:
    avisos = mensaje.get("avisos_seguridad") or []
    for av in avisos:
        control = av.get("control")
        accion = av.get("accion")
        if control == "pii":
            st.caption("🔒 Guardrail PII: oculté datos personales antes de procesarlos.")
        elif control == "prompt_injection":
            icono = "🛡️" if accion == "bloqueado" else "⚠️"
            st.caption(
                f"{icono} Guardrail Inyección ({accion}): "
                f"{', '.join(av.get('reglas') or ['regla activa'])}."
            )
        elif control == "fuga_prompt":
            st.caption("🛡️ Guardrail Salida: bloqueé posible exposición del prompt del sistema.")
        elif control == "respuesta_sin_respaldo":
            icono = "🛡️" if accion == "bloqueado" else "⚠️"
            st.caption(
                f"{icono} Guardrail Respaldo ({accion}): veracidad sobre afirmaciones normativas."
            )


def mostrar_traza(mensaje: dict) -> None:
    eventos = mensaje.get("eventos") or []
    metricas = mensaje.get("metricas") or {}
    tid = mensaje.get("trace_id") or ""
    if not eventos and not metricas and not tid:
        return
    herramientas = sum(1 for evento in eventos if evento.get("tipo") == "herramienta")
    with st.expander(
        f"🧠 Traza ReAct · {herramientas} herramienta(s) · plan y observaciones",
        expanded=False,
    ):
        if metricas or tid:
            lat = float(metricas.get("latencia_total_ms", 0) or 0)
            tok = int(metricas.get("tokens_total", 0) or 0)
            tid_abrev = tid[:8] if tid else "n/a"
            modelo_usado = mensaje.get("modelo") or st.session_state.get("llm_model", LLM_MODEL)
            costo = _estimar_costo_usd(metricas, modelo_usado)
            parte_costo = f" · 💵 ~USD {costo:.5f}" if costo is not None else ""
            st.caption(
                f"⏱️ {lat:.0f} ms · 🪙 {tok} tokens{parte_costo} · 🆔 traza `{tid_abrev}`"
            )
            try:
                st.page_link(
                    "pages/1_Observabilidad.py",
                    label="Ver telemetría en Dashboard",
                    icon="📊",
                )
            except Exception:
                pass

        for evento in eventos:
            if evento.get("tipo") == "plan":
                st.markdown(
                    '<div class="dq-paso"><span class="dq-titulo">Plan</span><br>'
                    f'<span class="dq-detalle">{evento.get("detalle", "")}</span></div>',
                    unsafe_allow_html=True,
                )
                continue

            icono = ICONOS_HERRAMIENTA.get(evento.get("nombre"), "🛠")
            estado = "✅" if evento.get("ok") else "⚠️"
            st.markdown(
                f'<div class="dq-paso"><span class="dq-titulo">{icono} '
                f'{evento.get("nombre", "herramienta")}</span> {estado}</div>',
                unsafe_allow_html=True,
            )
            argumentos = evento.get("argumentos") or {}
            if argumentos:
                st.code(
                    json.dumps(argumentos, ensure_ascii=False, indent=2),
                    language="json",
                )
            st.caption(_resumen_resultado(evento))


def mostrar_fuentes(mensaje: dict) -> None:
    fuentes = mensaje.get("fuentes") or []
    if not fuentes:
        return
    with st.expander(f"📚 Fuentes consultadas · {len(fuentes)} fragmento(s)"):
        for fuente in fuentes:
            st.markdown(
                '<div class="dq-fuente">'
                f'<span class="dq-seccion">{fuente.get("seccion", "")} — '
                f'{fuente.get("titulo", "")}</span>'
                f'<span class="dq-score">{float(fuente.get("relevancia", 0)):.3f}</span>'
                "</div>",
                unsafe_allow_html=True,
            )
        st.caption(
            "Relevancia coseno (0 a 1) calculada por el modelo de embeddings "
            f"`{EMBEDDINGS_MODEL}`. Las fuentes se recuperan de ChromaDB."
        )


def mostrar_borradores(mensaje: dict, posicion: int) -> None:
    borradores = mensaje.get("borradores") or []
    for numero, borrador in enumerate(borradores):
        with st.expander(
            f"📄 Borrador generado · {borrador.get('titulo', 'Documento')}",
            expanded=True,
        ):
            st.caption(
                "Revísalo, completa los campos entre corchetes y fírmalo antes "
                "de presentarlo. No reemplaza la orientación de la Dirección de "
                "Escuela."
            )
            st.markdown(borrador.get("contenido", ""))
            nombre_archivo = Path(borrador.get("archivo", "borrador.md")).name
            st.download_button(
                "⬇️ Descargar borrador (.md)",
                data=borrador.get("contenido", ""),
                file_name=nombre_archivo,
                mime="text/markdown",
                key=f"descarga_{posicion}_{numero}_{borrador.get('id', 'doc')}",
                width="stretch",
            )


def procesar_pregunta(pregunta: str) -> None:
    st.session_state.mensajes.append({"role": "user", "content": pregunta})
    with st.chat_message("user", avatar="🧑"):
        st.markdown(pregunta)

    modelo_activo = st.session_state.get("llm_model", LLM_MODEL)
    with st.chat_message("assistant", avatar="🎓"):
        try:
            with st.spinner("Duqui está razonando y consultando las fuentes…"):
                resultado = obtener_agente().responder(pregunta).como_dict()
        except ErrorConfiguracion as exc:
            resultado = {"respuesta": f"⚙️ {exc}", "fuentes": [], "eventos": []}
        except ErrorAgente as exc:
            resultado = {"respuesta": f"⚠️ {exc}", "fuentes": [], "eventos": []}
        except Exception as exc:  # noqa: BLE001
            resultado = {
                "respuesta": (
                    "⚠️ Ocurrió un error inesperado al procesar tu consulta. "
                    f"Detalle: `{exc}`"
                ),
                "fuentes": [],
                "eventos": [],
            }

        st.markdown(resultado["respuesta"])
        mostrar_avisos_seguridad(resultado)
        mostrar_fuentes(resultado)
        mostrar_traza({**resultado, "modelo": modelo_activo})
        mostrar_borradores(resultado, len(st.session_state.mensajes))

    st.session_state.mensajes.append(
        {
            "role": "assistant",
            "content": resultado["respuesta"],
            "fuentes": resultado.get("fuentes", []),
            "eventos": resultado.get("eventos", []),
            "borradores": resultado.get("borradores", []),
            "herramientas_usadas": resultado.get("herramientas_usadas", []),
            "trace_id": resultado.get("trace_id"),
            "metricas": resultado.get("metricas", {}),
            "avisos_seguridad": resultado.get("avisos_seguridad", []),
            "modelo": modelo_activo,
        }
    )


_inicializar_estado()

st.markdown(
    """
    <div class="dq-encabezado">
        <div class="dq-icono">🎓</div>
        <div>
            <h1>Duqui · Agente Estudiantil Duoc UC</h1>
            <p>RAG semántico + 7 herramientas + memoria + guardrails + trazabilidad ReAct</p>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)
st.markdown(
    '<div class="dq-chips">'
    '<span class="dq-chip">LangChain / LangGraph</span>'
    '<span class="dq-chip">ChromaDB · E5</span>'
    f'<span class="dq-chip">Memoria {MEMORIA_MAX_TURNOS} turnos</span>'
    '<span class="dq-chip">7 herramientas</span>'
    '<span class="dq-chip">Guardrails OWASP</span>'
    '<span class="dq-chip">Telemetría JSONL</span>'
    '<span class="dq-chip dq-demo">EFT · ISY0101 · 007D_OLS</span>'
    "</div>",
    unsafe_allow_html=True,
)

api_key_actual = st.session_state.llm_api_key
base_url_actual = st.session_state.llm_base_url
modelo_actual = st.session_state.llm_model
reasoning_actual = st.session_state.llm_reasoning_effort
proveedor_actual = nombre_proveedor(base_url_actual)

with st.sidebar:
    st.markdown("### 🎓 Duqui")
    st.caption("Agente estudiantil · Duoc UC")
    try:
        st.page_link("web.py", label="🎓 Chat Duqui", icon="💬")
        st.page_link("pages/1_Observabilidad.py", label="📊 Observabilidad", icon="📊")
    except Exception:
        pass
    st.divider()

    st.markdown("**Proveedor y modelo**")
    st.markdown(f"`{proveedor_actual}` · `{modelo_actual}`")
    estado_clave = (
        f"🔑 Clave definida ({len(api_key_actual)} chars)"
        if api_key_actual
        else "⚠️ Sin API key"
    )
    st.caption(f"{estado_clave} · razonamiento `{reasoning_actual or 'default'}`")

    with st.expander("🔑 Configurar proveedor / modelo"):
        nueva_clave = st.text_input(
            "API Key",
            value=api_key_actual,
            type="password",
            help="Por defecto se lee desde .env (OpenRouter: sk-or-v1-...).",
        )
        preset_actual = (
            proveedor_actual if proveedor_actual in PROVEEDORES_PRESET else "Personalizado"
        )
        sel_proveedor = st.selectbox(
            "Proveedor",
            list(PROVEEDORES_PRESET.keys()),
            index=list(PROVEEDORES_PRESET.keys()).index(preset_actual),
        )
        url_sugerida = PROVEEDORES_PRESET[sel_proveedor] or base_url_actual
        nueva_url = st.text_input("LLM_BASE_URL", value=url_sugerida)
        nuevo_modelo = st.text_input("LLM_MODEL", value=modelo_actual)
        nuevo_reasoning = st.selectbox(
            "LLM_REASONING_EFFORT",
            ["low", "medium", "high", ""],
            index=["low", "medium", "high", ""].index(
                reasoning_actual if reasoning_actual in ("low", "medium", "high", "") else "low"
            ),
        )

        col_a, col_b = st.columns(2)
        if col_a.button("Aplicar", width="stretch"):
            st.session_state.llm_api_key = nueva_clave.strip()
            st.session_state.llm_base_url = nueva_url.strip()
            st.session_state.llm_model = nuevo_modelo.strip()
            st.session_state.llm_reasoning_effort = nuevo_reasoning.strip()
            cargar_agente_lc.clear()
            st.rerun()
        if col_b.button("Recargar .env", width="stretch"):
            _recargar_desde_env()
            st.rerun()

        if st.button("🧪 Probar conexión", width="stretch"):
            try:
                llm_prueba = crear_llm(
                    api_key=nueva_clave.strip(),
                    base_url=nueva_url.strip(),
                    model=nuevo_modelo.strip(),
                    max_tokens=64,
                    reasoning_effort=nuevo_reasoning.strip(),
                )
                resp = llm_prueba.invoke("Responde únicamente con la palabra OK.")
                st.success(f"Conexión exitosa: {str(getattr(resp, 'content', resp))[:80]}")
            except Exception as exc:  # noqa: BLE001
                st.error(f"Error al probar conexión: {exc}")

    st.markdown("**Embeddings y recuperación**")
    st.markdown(f"`{EMBEDDINGS_MODEL}`")
    st.caption(
        f"ChromaDB · top {FRAGMENTOS_POR_DEFECTO} · umbral {UMBRAL_RELEVANCIA:.2f}"
    )

    memoria_actual = obtener_memoria()
    st.markdown("**Memoria de corto plazo**")
    st.caption(
        f"Ventana deslizante · {memoria_actual.turnos()} / {MEMORIA_MAX_TURNOS} turnos"
    )

    st.markdown("**Guardrails de seguridad (IE11)**")
    st.caption(
        f"PII: `{'activo' if GUARDRAIL_PII else 'off'}` · "
        f"Inyección: `{GUARDRAIL_INYECCION}` · "
        f"Respaldo: `{GUARDRAIL_RESPALDO}`"
    )

    st.divider()
    st.markdown("**Herramientas del agente (7)**")
    st.caption("🔎 buscar_reglamentos · consulta semántica")
    st.caption("📅 consultar_fecha_actual · fecha de hoy")
    st.caption("🎉 consultar_feriados · date.nager.at")
    st.caption("⏳ calcular_plazo · días hábiles")
    st.caption("📝 redactar_borrador · escritura")
    st.caption("📂 listar_borradores · memoria de artefactos")
    st.caption("📄 leer_borrador · recuperar documento")

    st.divider()
    if st.button("🧹 Limpiar conversación", width="stretch"):
        st.session_state.mensajes = []
        st.session_state.memoria = MemoriaConversacional(
            max_turnos=MEMORIA_MAX_TURNOS, ruta=None
        )
        st.rerun()

    with st.expander("⚙️ Estado del índice"):
        indice = _cargar_indice_silencioso(
            forzar_carga=st.session_state.pop("forzar_carga_indice", False)
        )
        if indice.get("error"):
            st.error(indice["error"])
        else:
            st.metric("Fragmentos indexados", indice.get("fragmentos", 0))
            st.caption(f"Modelo: `{indice.get('modelo', EMBEDDINGS_MODEL)}`")
            st.caption("Directorio: `.chroma/` (persistente)")
            st.caption("Índice semántico listo para consultar.")
        if st.button("🔄 Verificar índice vectorial", width="stretch"):
            cargar_indice.clear()
            st.session_state.forzar_carga_indice = True
            st.rerun()

    st.caption("Autor: Benjamín Quiroz · ISY0101 · 007D_OLS")


if not api_key_actual:
    st.error(
        "Falta configurar la API key del modelo. Pégala aquí abajo para esta "
        "sesión o configúrala en un archivo `.env` a partir de `.env.example`."
    )
    clave_rapida = st.text_input(
        "Pega tu API key de OpenRouter (sk-or-v1-...)",
        type="password",
        key="input_api_key_inicio",
    )
    if st.button("Usar API key en esta sesión"):
        if clave_rapida.strip():
            st.session_state.llm_api_key = clave_rapida.strip()
            cargar_agente_lc.clear()
            st.rerun()
        else:
            st.warning("Ingresa una clave válida antes de continuar.")

    st.code(
        "LLM_API_KEY=sk-or-v1-...\n"
        "LLM_BASE_URL=https://openrouter.ai/api/v1\n"
        "LLM_MODEL=deepseek/deepseek-v4.1-flash-1017\n"
        "LLM_MAX_TOKENS=4000\n"
        "LLM_REASONING_EFFORT=low",
        language="bash",
    )
    st.caption("Genera tu clave en https://openrouter.ai/keys")
    st.stop()

if not st.session_state.mensajes:
    st.markdown("#### ¿En qué te puedo ayudar hoy?")
    st.caption(
        "Puedo buscar en los reglamentos, calcular plazos, consultar feriados y "
        "redactar borradores. También entiendo preguntas con errores de escritura."
    )
    columnas = st.columns(2)
    for posicion, sugerencia in enumerate(SUGERENCIAS):
        if columnas[posicion % 2].button(
            sugerencia,
            width="stretch",
            key=f"sugerencia_{posicion}",
        ):
            st.session_state.pregunta_pendiente = sugerencia
            st.rerun()

for posicion, mensaje in enumerate(st.session_state.mensajes):
    avatar = "🧑" if mensaje["role"] == "user" else "🎓"
    with st.chat_message(mensaje["role"], avatar=avatar):
        st.markdown(mensaje["content"])
        if mensaje["role"] == "assistant":
            mostrar_avisos_seguridad(mensaje)
            mostrar_fuentes(mensaje)
            mostrar_traza(mensaje)
            mostrar_borradores(mensaje, posicion)

pregunta = st.chat_input(
    "Escribe tu duda sobre matrícula, becas, ramos, pagos o trámites…"
)
if st.session_state.pregunta_pendiente:
    pregunta = st.session_state.pregunta_pendiente
    st.session_state.pregunta_pendiente = None

if pregunta:
    procesar_pregunta(pregunta)

st.markdown(
    '<div class="dq-pie">Proyecto académico · Benjamín Quiroz · ISY0101 (007D_OLS) · '
    "Las respuestas institucionales se basan en la base de conocimiento y se "
    "citan con su fuente.</div>",
    unsafe_allow_html=True,
)
