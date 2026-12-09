import os
import re
import signal
import time
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="Generador de datasets", layout="wide")

st.markdown(
    """
    <style>
        /* Tamaño base de texto, etiquetas, inputs, botones y sidebar */
        html, body, [class*="st-"], .stMarkdown, .stTextInput input, .stNumberInput input,
        .stSelectbox div, .stRadio label, .stCheckbox label, label, p, li, button {
            font-size: 1.08rem !important;
        }

        /* Títulos y subtítulos proporcionalmente más grandes */
        h1 {
            font-size: 2.3rem !important;
        }
        h2, .stSubheader {
            font-size: 1.65rem !important;
        }
        h3 {
            font-size: 1.35rem !important;
        }

        /* Inputs de texto y número más cómodos de leer */
        input {
            font-size: 1.08rem !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📊 Generador de Datasets")

# --- Mini-Ayuda Superior ---
with st.expander("ℹ️ Ayuda rápida: constantes y funciones en fórmulas", expanded=True):
    c_help1, c_help2, c_help3 = st.columns(3)
    with c_help1:
        st.markdown(
            """
            **Constantes y variable:**
            * `t`: vector de tiempo/parámetro
            * `pi` o `\\pi`: $\\pi \\approx 3.14159$
            * `e`: número de Euler $e \\approx 2.71828$
            """
        )
    with c_help2:
        st.markdown(
            """
            **Funciones trigonométricas y exponenciales:**
            * `sin(x)` / `\\sin(x)`, `cos(x)` / `\\cos(x)`, `tan(x)` / `\\tan(x)`
            * `exp(x)` / `\\exp(x)`
            * `ln(x)` o `log(x)` / `\\log(x)` (logaritmo natural)
            * `sqrt(x)` / `\\sqrt(x)`
            """
        )
    with c_help3:
        st.markdown(
            """
            **Sintaxis y operadores:**
            * Potencias: `t^2` o `t**2`
            * Multiplicación implícita soportada: `2t`, `3sin(2pi*t)`, `(t+1)cos(t)`
            * Ruido: `Amp * x` (aditivo) o `1 + Amp * x` (multiplicativo), con $x \\in [-1, 1]$ uniforme.
            """
        )


def parse_formula(expr: str) -> str:
    """Convierte notación tipo LaTeX/matemática sencilla a expresión evaluable con numpy."""
    s = expr.strip()
    if not s:
        raise ValueError("La fórmula no puede estar vacía.")

    # Reemplazos de comandos LaTeX y alias comunes
    replacements = [
        (r"\sin", "sin"),
        (r"\cos", "cos"),
        (r"\tan", "tan"),
        (r"\exp", "exp"),
        (r"\sqrt", "sqrt"),
        (r"\pi", "pi"),
        (r"\ln", "log"),
        (r"\log", "log"),
        ("^", "**"),
        ("{", "("),
        ("}", ")"),
    ]
    for old, new in replacements:
        s = s.replace(old, new)

    # Multiplicación implícita básica: número seguido de letra/paréntesis, o ')' seguido de '(' o letra
    s = re.sub(r"(?<=[0-9.])(?=[A-Za-z_(])", "*", s)
    s = re.sub(r"(?<=\))(?=[A-Za-z0-9_(])", "*", s)

    return s


def eval_formula(expr: str, t_arr: np.ndarray) -> np.ndarray:
    parsed = parse_formula(expr)
    env = {
        "np": np,
        "t": t_arr,
        "pi": np.pi,
        "e": np.e,
        "sin": np.sin,
        "cos": np.cos,
        "tan": np.tan,
        "exp": np.exp,
        "sqrt": np.sqrt,
        "log": np.log,
    }
    result = eval(parsed, {"__builtins__": {}}, env)
    arr = np.asarray(result, dtype=float)
    if arr.ndim == 0:
        return np.full_like(t_arr, arr.item(), dtype=float)
    return arr.flatten()


def apply_noise(values: np.ndarray, mode: str, amp: float, rng: np.random.Generator) -> np.ndarray:
    if mode == "Sin ruido" or amp == 0.0:
        return values
    x = rng.uniform(-1.0, 1.0, size=values.shape)
    if mode == "Aditivo":
        return values + amp * x
    if mode == "Multiplicativo":
        return values * (1.0 + amp * x)
    return values


def make_unique_header(label: str, fallback: str, existing: set[str]) -> str:
    base = label.strip() if label and label.strip() else fallback.strip()
    if not base:
        base = "col"
    if base not in existing:
        existing.add(base)
        return base
    idx = 2
    while f"{base}_{idx}" in existing:
        idx += 1
    unique = f"{base}_{idx}"
    existing.add(unique)
    return unique


def format_latex_label(label: str) -> str:
    clean = label.strip()
    if not clean:
        return ""
    if clean.startswith("$") and clean.endswith("$"):
        return clean
    return f"${clean}$"


def export_dataset(df: pd.DataFrame, fmt: str) -> tuple[bytes, str, str]:
    if fmt == "CSV (.csv)":
        content = df.to_csv(index=False)
        return content.encode("utf-8"), "Datos.csv", "text/csv"

    # Formato .dat separado por espacios con cabecera comentada con '#'
    header_line = "# " + " ".join(str(col) for col in df.columns)
    body_lines = df.to_csv(sep=" ", index=False, header=False).splitlines()
    content = "\n".join([header_line, *body_lines]) + "\n"
    return content.encode("utf-8"), "Datos.dat", "text/plain"


@st.dialog("¿Cerrar la aplicación?")
def confirmar_cierre():
    st.write("Se detendrá el servidor de Streamlit y perderás cualquier dato no guardado.")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Sí, finalizar", type="primary", use_container_width=True):
            st.warning("Apagando servidor...")
            time.sleep(1)
            os.kill(os.getpid(), signal.SIGTERM)
    with col2:
        if st.button("Cancelar", use_container_width=True):
            st.rerun()


# --- Configuración Lateral ---
with st.sidebar:
    st.header("Configuración")
    t_min = st.number_input("t inicial", value=0.0)
    t_max = st.number_input("t final", value=10.0)
    n_points = st.number_input("Número de puntos", min_value=2, value=500, step=1)
    num_y = st.number_input("Número de columnas Y", min_value=1, value=2, step=1)
    seed = st.number_input("Semilla aleatoria (seed)", value=42, step=1)
    export_fmt = st.radio("Formato de exportación", ["CSV (.csv)", "DAT (.dat)"], index=0)

    st.divider()
    if st.button("Finalizar aplicación", type="primary", use_container_width=True):
        confirmar_cierre()

if t_min >= t_max:
    st.warning("`t inicial` debe ser menor que `t final`.")
    st.stop()

t = np.linspace(t_min, t_max, int(n_points))
rng = np.random.default_rng(int(seed))

# --- Filas de Ecuaciones ---
st.subheader("Definición de Columnas y Ruido")

rows_config = []

# Fila 0: Columna X (índice 1 del DataFrame tras 't')
rx1, rx2, rx3, rx4 = st.columns([3.0, 2.2, 3.0, 1.5])
with rx1:
    f_x = st.text_input("Fórmula Eje X (Col 2)", value="cos(t)", key="formula_x")
with rx2:
    lbl_x = st.text_input("Etiqueta LaTeX (Eje X)", value=r"\cos(t)", key="label_x")
with rx3:
    noise_x = st.radio(
        "Ruido Eje X",
        ["Sin ruido", "Aditivo", "Multiplicativo"],
        horizontal=True,
        key="noise_x",
    )
with rx4:
    amp_x = st.number_input("Amp X", min_value=0.0, value=0.05, step=0.01, format="%.4f", key="amp_x")

rows_config.append(
    {"formula": f_x, "label": lbl_x, "fallback": f_x, "noise": noise_x, "amp": amp_x}
)

# Filas siguientes: Columnas Y (índices 2+ del DataFrame)
for i in range(int(num_y)):
    default_f = "sin(t)" if i == 0 else "0.1*t"
    default_lbl = r"\sin(t)" if i == 0 else r"0.1t"

    c1, c2, c3, c4 = st.columns([3.0, 2.2, 3.0, 1.5])
    with c1:
        f_y = st.text_input(f"Fórmula Y_{i+1}", value=default_f, key=f"formula_y_{i}")
    with c2:
        lbl_y = st.text_input(f"Etiqueta LaTeX Y_{i+1}", value=default_lbl, key=f"label_y_{i}")
    with c3:
        noise_y = st.radio(
            f"Ruido Y_{i+1}",
            ["Sin ruido", "Aditivo", "Multiplicativo"],
            horizontal=True,
            key=f"noise_y_{i}",
        )
    with c4:
        amp_y = st.number_input(
            f"Amp Y_{i+1}",
            min_value=0.0,
            value=0.05,
            step=0.01,
            format="%.4f",
            key=f"amp_y_{i}",
        )

    rows_config.append(
        {"formula": f_y, "label": lbl_y, "fallback": f_y, "noise": noise_y, "amp": amp_y}
    )

# --- Procesamiento ---
try:
    used_headers = {"t"}
    data = {"t": t}
    display_labels = {"t": "$t$"}
    col_keys = []

    for idx, cfg in enumerate(rows_config):
        raw_vals = eval_formula(cfg["formula"], t)
        noisy_vals = apply_noise(raw_vals, cfg["noise"], cfg["amp"], rng)
        header = make_unique_header(cfg["label"], cfg["fallback"], used_headers)
        data[header] = noisy_vals
        display_labels[header] = format_latex_label(cfg["label"]) or header
        col_keys.append(header)

    df = pd.DataFrame(data)
    all_columns = df.columns.tolist()  # [0]='t', [1]=X, [2:]=Ys

    # --- Gráficos ---
    st.divider()
    show_3d = False
    if len(all_columns) >= 3:
        st.subheader("Visualización Especial")
        show_3d = st.checkbox("¿Deseas generar un gráfico 3D de curva paramétrica?")

    if show_3d:
        c1, c2, c3 = st.columns(3)
        with c1:
            col_3dx = st.selectbox("Eje X (3D)", all_columns, index=1)
        with c2:
            col_3dy = st.selectbox("Eje Y (3D)", all_columns, index=2)
        with c3:
            col_3dz = st.selectbox("Eje Z (3D)", all_columns, index=0)

        fig_3d = go.Figure(
            data=[
                go.Scatter3d(
                    x=df[col_3dx],
                    y=df[col_3dy],
                    z=df[col_3dz],
                    mode="lines",
                    line=dict(color="blue", width=4),
                )
            ]
        )
        fig_3d.update_layout(
            scene=dict(
                xaxis_title=display_labels.get(col_3dx, col_3dx),
                yaxis_title=display_labels.get(col_3dy, col_3dy),
                zaxis_title=display_labels.get(col_3dz, col_3dz),
            )
        )
        st.plotly_chart(fig_3d, use_container_width=True)
    else:
        # Columna índice 1 en función de columnas desde índice 2 en adelante
        x_col = all_columns[1]
        y_cols = all_columns[2:]

        fig_2d = go.Figure()
        for y_col in y_cols:
            fig_2d.add_trace(
                go.Scatter(
                    x=df[x_col],
                    y=df[y_col],
                    mode="lines",
                    name=display_labels.get(y_col, y_col),
                )
            )
        fig_2d.update_layout(
            xaxis_title=display_labels.get(x_col, x_col),
            yaxis_title="Valor",
            hovermode="x unified",
        )
        st.plotly_chart(fig_2d, use_container_width=True)

    # --- Vista Previa y Descarga ---
    st.divider()
    st.subheader("Vista Previa y Descarga")
    st.dataframe(df.head(10), use_container_width=True)

    file_bytes, file_name, mime_type = export_dataset(df, export_fmt)
    st.download_button(
        f"💾 Descargar {file_name}",
        data=file_bytes,
        file_name=file_name,
        mime=mime_type,
    )

except Exception as e:
    st.error(f"Error al procesar las ecuaciones: {e}")
