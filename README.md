# 📰 Álgebra News Agent

Agente inteligente en Python diseñado para la ingesta, filtrado, redacción y distribución automatizada de boletines de noticias ejecutivas (*newsletters*) sobre gobernanza de datos, inteligencia artificial y transformación digital.

---

## 🚀 Características Principales

- **Búsqueda Automatizada**: Recuperación de noticias recientes utilizando **SerpApi** (Google News) basándose en temáticas rotativas configurables (`config/queries.txt`).
- **Filtrado Inteligente por IA**: Evaluación y puntuación de relevancia con **Google Gemini AI** para seleccionar únicamente el contenido de mayor valor estratégico.
- **Redacción Multitarget**: Generación de versiones adaptadas para tres perfiles de audiencia:
  - **CIO**: Enfoque técnico y de arquitectura.
  - **Público General / Negocio**: Enfoque claro, divulgativo y de impacto organizacional.
  - **C-Level (Directivo)**: Resumen ejecutivo conciso orientado a toma de decisiones y ROI.
- **Almacenamiento y Deduplicación**: Base de datos SQLite3 para evitar repetir noticias en futuros envíos.
- **Despacho Seguro vía Microsoft 365**: Envío masivo/individual a través de **Microsoft Graph API (MSAL)** garantizando el cumplimiento de normativas de privacidad de datos (ej. Ley 1581).

---

## 🛠️ Requisitos Previos

- **Python 3.10** o superior.
- Cuenta activa y credenciales en:
  1. **Google AI Studio** (para Gemini API).
  2. **SerpApi** (para búsqueda de noticias).
  3. **Microsoft Azure Entra ID / M365** (para envío de correos por Graph API).

---

## 📦 Instalación

1. **Clonar el repositorio** (o descargar el código):
   ```bash
   git clone https://github.com/tu-usuario/algebra-news-agent.git
   cd algebra-news-agent
   ```

2. **Crear y activar un entorno virtual**:
   ```bash
   # En Windows
   python -m venv venv
   .\venv\Scripts\activate

   # En Linux / macOS
   python3 -m venv venv
   source venv/bin/activate
   ```

3. **Instalar dependencias**:
   ```bash
   pip install -r requirements.txt
   ```

---

## 🔐 Configuración de Variables de Entorno (`.env`)

El proyecto utiliza un archivo `.env` para gestionar de forma segura todas las credenciales y parámetros del sistema.

### Paso 1: Generar el archivo `.env` local

Copia la plantilla incluida [`.env.example`](.env.example) y renómbrala a `.env`:

```bash
# En Windows (PowerShell)
copy .env.example .env

# En Linux / macOS / Bash
cp .env.example .env
```

### Paso 2: Obtener y completar las variables de entorno

Abre el nuevo archivo `.env` con tu editor de código y completa los campos:

#### 1. Google Gemini AI (`GEMINI_API_KEY`)
- Ingresa a [Google AI Studio](https://aistudio.google.com/).
- Inicia sesión con tu cuenta de Google y selecciona **Create API Key**.
- Copia la clave generada en `GEMINI_API_KEY`.
- *Opcional*: Ajusta `GEMMA_MODEL_NAME` (por defecto `gemma-4-31b-it`), `BATCH_SIZE`, `UMBRAL_PUNTAJE` y `MAX_NOTICIAS`.

#### 2. SerpApi (`SERPAPI_KEY`)
- Regístrate o inicia sesión en [SerpApi](https://serpapi.com/).
- Ve a tu Dashboard y copia tu **Private API Key**.
- Pégala en la variable `SERPAPI_KEY`.
- *Opcional*: `SEARCH_TIME_RANGE=qdr:w` filtra noticias de la última semana (`qdr:d` para el último día, `qdr:m` para el último mes).

#### 3. Microsoft 365 / Azure Entra ID (`M365_*`)
Para habilitar el envío automático de correos institucionales:
1. Ve a [Azure Portal - App Registrations](https://portal.azure.com/#view/Microsoft_AAD_IAM/ActiveDirectoryMenuBlade/~/RegisteredApps).
2. Haz clic en **New registration** y registra la aplicación.
3. Copia el **Directory (tenant) ID** a `M365_TENANT_ID`.
4. Copia el **Application (client) ID** a `M365_CLIENT_ID`.
5. En **Certificates & secrets**, crea un nuevo Client Secret y copia el **Value** a `M365_CLIENT_SECRET`.
6. En **API permissions**, añade el permiso de tipo *Application*: `Mail.Send` dentro de Microsoft Graph, y concede el consentimiento de administrador (*Grant admin consent*).
7. Define `M365_SENDER_EMAIL` con la casilla autorizada para enviar los correos.
8. Define `RECIPIENT_EMAIL` con la lista de correos destinatarios. Puedes ingresar una o varias direcciones separadas por coma `,` (ej. `persona1@empresa.com, persona2@empresa.com`). El agente procesará el vector y enviará el boletín de manera individual a cada destinatario para preservar la privacidad del campo *To*.

---

## 🏃‍♂️ Ejecución del Agente

Una vez configurado el archivo `.env`, ejecuta el script principal:

```bash
python main.py
```

El script realizará las siguientes acciones:
1. Inicializar la base de datos SQLite (`algebra_news.db`).
2. Leer las consultas temáticas de `config/queries.txt`.
3. Consultar noticias en vivo vía SerpApi.
4. Filtrar y puntuar las noticias utilizando Gemini AI.
5. Generar las distintas perspectivas de redacción.
6. Renderizar la plantilla HTML (`templates/newsletter.html`).
7. Despachar el boletín vía Microsoft 365.

---

## 🛡️ Doble Inspección de Seguridad y Buenas Prácticas para GitHub

### ⚠️ Regla de Oro
**NUNCA subas el archivo `.env` real a GitHub o a ningún repositorio público ni privado.**

### Medidas de Seguridad Implementadas:
1. **Archivo `.gitignore` Configurado**: El archivo `.env` original está excluido explícitamente en el [.gitignore](.gitignore) para evitar que Git rastree tus claves privadas o contraseñas.
2. **Plantilla Limpia (`.env.example`)**: Se provee únicamente una estructura de demostración con valores ficticios (`tu_gemini_api_key_aqui`, UUIDs en ceros, etc.).
3. **Escaneo de Fugas de Datos Realizado**: Se ha efectuado un doble escaneo de seguridad en todo el código fuente del proyecto (`main.py`, `services/`, `config/`, `prompts/`), confirmando que **no existen credenciales, tokens ni claves API expuestas**.
4. **Almacenamiento Local**: Los archivos de base de datos (`*.db`), logs (`logs/`) y carpetas virtuales (`venv/`) también se encuentran excluidos en Git.

---

## 📄 Licencia

Este proyecto está liberado bajo la Licencia **MIT**. Eres libre de usarlo, modificarlo, adaptarlo y distribuirlo para proyectos personales o comerciales.
