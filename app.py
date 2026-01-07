import sys
from pathlib import Path

# Add project root to Python path
sys.path.insert(0, str(Path(__file__).parent))

import logging
import streamlit as st
import yaml
from datetime import datetime
import json
import time
import io

from src.core import llm_client, llm_config, config
from src.rag import retrieve as rag_retrieve
from src.export.to_docx import export_to_docx
from src.export.to_xlsx import export_template_xlsx

# Disable ALL logging for Streamlit (causes file handle conflicts with reruns)
# Create a dummy logger that does nothing
class DummyLogger:
    """A logger that does nothing - prevents file handle issues with Streamlit."""
    def debug(self, *args, **kwargs): pass
    def info(self, *args, **kwargs): pass
    def warning(self, *args, **kwargs): pass
    def error(self, *args, **kwargs): pass
    def critical(self, *args, **kwargs): pass
    def exception(self, *args, **kwargs): pass

logger = DummyLogger()

# Disable logging globally to prevent submodules from creating file handlers
logging.disable(logging.CRITICAL)


# Page configuration
st.set_page_config(
    page_title="Генератор Бизнес-Планов",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.8rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 1rem;
    }
    .sub-header {
        font-size: 1.3rem;
        color: #666;
        text-align: center;
        margin-bottom: 2rem;
    }
    .success-box {
        padding: 1rem;
        border-radius: 0.5rem;
        background-color: #d4edda;
        border: 1px solid #c3e6cb;
        color: #155724;
        margin: 1rem 0;
    }
    .info-box {
        padding: 1rem;
        border-radius: 0.5rem;
        background-color: #d1ecf1;
        border: 1px solid #bee5eb;
        color: #0c5460;
        margin: 1rem 0;
    }
    .warning-box {
        padding: 1rem;
        border-radius: 0.5rem;
        background-color: #fff3cd;
        border: 1px solid #ffeaa7;
        color: #856404;
        margin: 1rem 0;
    }
    .feature-box {
        padding: 1.5rem;
        border-radius: 0.5rem;
        background-color: #f8f9fa;
        border: 1px solid #dee2e6;
        margin: 1rem 0;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 2px;
    }
    .stTabs [data-baseweb="tab"] {
        padding: 10px 20px;
    }
    .preset-card {
        padding: 1rem;
        border-radius: 0.5rem;
        border: 1px solid #dee2e6;
        margin: 0.5rem 0;
        background-color: white;
    }
    .preset-card-user {
        border-left: 4px solid #1f77b4;
    }
    .preset-card-system {
        border-left: 4px solid #28a745;
    }
</style>
""", unsafe_allow_html=True)


# ============================================================================
# HELPER FUNCTIONS FROM GENERATE_FULL_PLAN.PY
# ============================================================================

import re

def load_text(path: Path) -> str:
    """Load text from file"""
    return path.read_text(encoding="utf-8")


def remove_citations(text: str) -> str:
    """Remove citation markers from text"""
    text = re.sub(r"\[[^\]]*стр\.[^\]]*\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\[[^\]]*pages[^\]]*\]", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\[[^\]]*source_file[^\]]*\]", "", text, flags=re.IGNORECASE)
    return text


def remove_placeholders(text: str) -> str:
    """Remove placeholder markers from text"""
    placeholders = [
        "business",
        "customer",
        "pricing",
        "funding",
        "team",
        "product",
        "costs",
        "business_data",
    ]
    for p in placeholders:
        text = re.sub(rf"\[[^\]]*{p}[^\]]*\]", "", text, flags=re.IGNORECASE)
    return text


def strip_markdown(text: str) -> str:
    """Remove markdown formatting"""
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)
    text = text.replace("**", "")
    text = text.replace("`", "")
    return text


def localize_kz(text: str) -> str:
    """Localize text for Kazakhstan"""
    text = text.replace("ООО", "ТОО")
    text = re.sub(r"\bруб\.?\b", "KZT", text, flags=re.IGNORECASE)
    text = text.replace("RUB", "KZT")
    return text


def clean_spacing(text: str) -> str:
    """Clean up extra spacing"""
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"\n\s+", "\n", text)
    return text.strip()


def clean_for_entrepreneur(text: str) -> str:
    """Apply all cleaning transformations"""
    text = remove_citations(text)
    text = remove_placeholders(text)
    text = strip_markdown(text)
    text = localize_kz(text)
    text = clean_spacing(text)
    return text


def build_prompt(section_name: str, business_profile: dict, retrieved_chunks: list, mode: str) -> str:
    """Build prompt for section generation"""
    if mode == "entrepreneur_kz":
        template = load_text(Path("prompts/section_writer_entrepreneur_kz.txt"))
        table_requirements = {
            "РЕЗЮМЕ": [
                "Project snapshot: Business type, City, Format, Target audience, Legal form, Currency",
                "Key financial highlights: Monthly revenue, Monthly profit, Break-even point, Initial investment",
                "Key risks & mitigations: Risk, Mitigation",
            ],
            "ОПИСАНИЕ БИЗНЕСА": [
                "Business model overview: Product/service, Clients, Revenue model, Pricing logic",
                "Products/services list: Name, Description, Share of sales, Price range",
                "Operating assumptions: Location, Working days, Hours, Capacity assumptions",
            ],
            "АНАЛИЗ РЫНКА": [
                "Target audience segments: Segment, Description, Estimated size, Frequency of purchase",
                "Local market size assumptions: Metric, Conservative, Base, Optimistic",
                "Competitor snapshot: Type of competitor, Avg price, Strengths, Weaknesses",
            ],
            "МАРКЕТИНГОВЫЙ ПЛАН": [
                "Marketing channels: Channel, Goal, Monthly budget, Expected effect",
                "Pricing strategy: Product group, Avg price, Rationale",
                "Promotion calendar: Action, Frequency, Purpose",
            ],
            "ПЛАН ПРОДАЖ": [
                "Sales assumptions: Clients/day, Avg check, Conversion, Growth rate",
                "Monthly sales forecast: Month, Clients, Revenue",
                "Sales channels: Channel, Share, Notes",
            ],
            "ПРОИЗВОДСТВЕННЫЙ ПЛАН": [
                "Key operational processes: Process, Description, Responsibility",
                "Equipment & resources: Item, Purpose, Quantity",
                "Capacity assumptions: Metric, Value, Comment",
            ],
            "ОРГАНИЗАЦИОННЫЙ ПЛАН": [
                "Organizational structure: Role, Headcount, Key responsibilities",
                "Staffing assumptions: Position, Salary, Schedule",
                "Key management processes: Process, Frequency, Responsible",
            ],
            "ФИНАНСОВЫЙ ПЛАН": [
                "Key assumptions",
                "CAPEX",
                "Monthly P&L",
                "Cash Flow",
                "Break-even analysis",
            ],
            "РИСКИ И ГАРАНТИИ": [
                "Risk register: Risk, Probability, Impact, Mitigation",
                "Operational guarantees: Area, Control mechanism",
            ],
        }
        reqs = "\n".join([f"- {r}" for r in table_requirements.get(section_name, [])])
        return (
            template
            + "\n\n"
            + f"Исходные данные бизнеса: {json.dumps(business_profile, ensure_ascii=False)}\n\n"
            + "Структурируй информацию в таблицах (можно в виде таблиц с разделителем |).\n"
            + "После каждой таблицы добавь 1-2 коротких предложения с выводом для предпринимателя.\n"
            + "Нужно минимум 1 таблица на раздел, а для раздела с требованиями — таблицы по каждому пункту.\n"
            + f"Требуемые таблицы:\n{reqs}\n\n"
            + f"Раздел: {section_name}\n"
        )

    citations_block = llm_client.format_chunk_citations(retrieved_chunks)
    return (
        "Ты эксперт по бизнес-планированию для малого и среднего бизнеса.\n\n"
        f"Исходные данные бизнеса: {json.dumps(business_profile, ensure_ascii=False)}\n\n"
        "Руководство из книги (цитируй фрагменты в формате [source_file, стр. X-Y]):\n"
        f"{citations_block}\n\n"
        f"Задача: Напиши раздел бизнес-плана \"{section_name}\".\n\n"
        "Требования:\n\n"
        "Пиши на русском, для МСБ.\n\n"
        "Используй данные из руководства.\n\n"
        "Если данных нет, явно укажи допущения.\n\n"
        "Включи таблицы с расчетами где уместно.\n\n"
        "Раздел:\n"
        "text\n"
    )


# ============================================================================
# PRESET MANAGEMENT FUNCTIONS
# ============================================================================

USER_PRESETS_FILE = Path("user_presets.yaml")


def load_system_presets():
    """Load system presets from presets.yaml"""
    presets_path = Path("presets.yaml")
    if not presets_path.exists():
        return {}
    with open(presets_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_user_presets():
    """Load user presets from user_presets.yaml"""
    if not USER_PRESETS_FILE.exists():
        return {}
    try:
        with open(USER_PRESETS_FILE, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception as e:
        st.error(f"Ошибка загрузки пользовательских пресетов: {e}")
        return {}


def save_user_presets(presets):
    """Save user presets to user_presets.yaml"""
    try:
        with open(USER_PRESETS_FILE, "w", encoding="utf-8") as f:
            yaml.dump(presets, f, allow_unicode=True, default_flow_style=False, sort_keys=False)
        return True
    except Exception as e:
        st.error(f"Ошибка сохранения пресетов: {e}")
        return False


def validate_preset(preset_data):
    """Validate preset data"""
    errors = []

    required_fields = ["business_name", "business_type"]
    for field in required_fields:
        if not preset_data.get(field):
            errors.append(f"Поле '{field}' обязательно для заполнения")

    return errors


def create_user_preset(key, preset_data):
    """Create a new user preset"""
    user_presets = load_user_presets()

    if key in user_presets:
        return False, "Пресет с таким ключом уже существует"

    errors = validate_preset(preset_data)
    if errors:
        return False, "\n".join(errors)

    user_presets[key] = preset_data
    if save_user_presets(user_presets):
        return True, "Пресет успешно создан"
    return False, "Ошибка сохранения"


def update_user_preset(key, preset_data):
    """Update existing user preset"""
    user_presets = load_user_presets()

    if key not in user_presets:
        return False, "Пресет не найден"

    errors = validate_preset(preset_data)
    if errors:
        return False, "\n".join(errors)

    user_presets[key] = preset_data
    if save_user_presets(user_presets):
        return True, "Пресет успешно обновлен"
    return False, "Ошибка сохранения"


def delete_user_preset(key):
    """Delete user preset"""
    user_presets = load_user_presets()

    if key not in user_presets:
        return False, "Пресет не найден"

    del user_presets[key]
    if save_user_presets(user_presets):
        return True, "Пресет успешно удален"
    return False, "Ошибка удаления"


def export_presets_to_yaml(presets):
    """Export presets to YAML string"""
    return yaml.dump(presets, allow_unicode=True, default_flow_style=False, sort_keys=False)


def import_presets_from_yaml(yaml_string):
    """Import presets from YAML string"""
    try:
        presets = yaml.safe_load(yaml_string)
        if not isinstance(presets, dict):
            return None, "Неверный формат YAML"
        return presets, None
    except Exception as e:
        return None, f"Ошибка парсинга YAML: {e}"


# ============================================================================
# GENERATION FUNCTIONS
# ============================================================================

def check_api_key():
    """Check if Gemini API key is configured"""
    key, source, _ = llm_config.resolve_api_key()
    return bool(key), source


def generate_business_plan(preset_key, preset_data, generate_docx, generate_xlsx, title, location):
    """Generate business plan with selected options"""

    # Prepare business profile
    business_profile = preset_data.copy()
    business_type = business_profile.get("business_type", "general")

    # Section titles
    SECTION_TITLES = [
        "РЕЗЮМЕ",
        "ОПИСАНИЕ БИЗНЕСА",
        "АНАЛИЗ РЫНКА",
        "МАРКЕТИНГОВЫЙ ПЛАН",
        "ПЛАН ПРОДАЖ",
        "ПРОИЗВОДСТВЕННЫЙ ПЛАН",
        "ОРГАНИЗАЦИОННЫЙ ПЛАН",
        "ФИНАНСОВЫЙ ПЛАН",
        "РИСКИ И ГАРАНТИИ",
    ]

    # Progress tracking
    progress_bar = st.progress(0)
    status_text = st.empty()

    # Generate sections
    state = {"sections": {}}
    total_sections = len(SECTION_TITLES)

    for idx, section in enumerate(SECTION_TITLES):
        logger.info(f"Generating section {idx + 1}/{total_sections}: {section}")
        status_text.text(f"Генерация раздела {idx + 1}/{total_sections}: {section}")
        progress_bar.progress((idx + 1) / total_sections)

        # Retrieve relevant chunks
        logger.debug(f"Retrieving RAG chunks for section: {section}")
        retrieved = rag_retrieve.retrieve(section, k=6, business_type=business_type)
        logger.debug(f"Retrieved {len(retrieved)} chunks")

        # Build prompt using entrepreneur_kz mode
        mode = config.OUTPUT_MODE  # Get mode from config (default: "entrepreneur_kz")
        prompt = build_prompt(section, business_profile, retrieved, mode)
        system_prompt = load_text(Path("prompts/system.txt"))

        # Generate text
        try:
            draft = llm_client.generate_text(system_prompt, prompt)

            # Apply cleaning for entrepreneur_kz mode
            final_text = draft
            if mode == "entrepreneur_kz":
                logger.debug(f"Applying entrepreneur_kz cleaning for section: {section}")
                final_text = clean_for_entrepreneur(draft)

            state["sections"][section] = {
                "title": section,
                "text": final_text.strip(),
                "raw_text": draft.strip(),
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            logger.info(f"Successfully generated section: {section}")
        except Exception as e:
            logger.error(f"Failed to generate section '{section}': {type(e).__name__}: {e}")
            st.error(f"Ошибка генерации раздела '{section}': {str(e)}")
            state["sections"][section] = {
                "title": section,
                "text": f"[Ошибка: Не удалось сгенерировать раздел - {str(e)}]",
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            }

    # Compile full text
    output = []
    for section in SECTION_TITLES:
        sec = state["sections"].get(section, {})
        text = sec.get("text", "")
        if text:
            output.append(section)
            output.append(text)
            output.append("")

    full_text = "\n".join(output).strip() + "\n"

    # Create output directory
    job_id = f"{preset_key}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    outputs_dir = Path("outputs") / job_id
    outputs_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"Created output directory: {outputs_dir}")

    generated_files = []

    # Generate DOCX
    if generate_docx:
        logger.info("Generating DOCX document")
        status_text.text("Создание DOCX документа...")
        docx_path = outputs_dir / "business_plan.docx"
        doc_title = title or business_profile.get("business_name", "Бизнес-план")
        date_str = datetime.now().strftime("%Y-%m-%d")
        export_to_docx(full_text, docx_path, doc_title, location, date_str)
        generated_files.append(("DOCX", docx_path))
        logger.info(f"DOCX generated: {docx_path}")

    # Generate XLSX
    if generate_xlsx:
        logger.info("Generating XLSX template")
        status_text.text("Создание XLSX шаблона...")
        xlsx_path = outputs_dir / "financials_template.xlsx"
        export_template_xlsx(xlsx_path, currency="KZT", horizon_months=12)
        generated_files.append(("XLSX", xlsx_path))
        logger.info(f"XLSX generated: {xlsx_path}")

    progress_bar.progress(1.0)
    status_text.text("✅ Генерация завершена!")

    return generated_files, outputs_dir


# ============================================================================
# UI PAGES
# ============================================================================

def show_about_section():
    """Display information about the tool"""
    st.markdown('<div class="main-header">О Системе</div>', unsafe_allow_html=True)

    tab1, tab2, tab3, tab4 = st.tabs([
        "📋 Что делает инструмент",
        "⚠️ Что НЕ делает",
        "💰 Финансовая логика",
        "👥 Для кого"
    ])

    with tab1:
        st.markdown("""
        ### Автоматическая генерация бизнес-планов

        Этот инструмент разработан для **стандартизации и ускорения** подготовки бизнес-планов.

        #### ✅ Что делает инструмент:

        **📄 Генерирует профессиональный бизнес-план в Word (DOCX)**
        - Использует стандартизированную структуру (формат ТЭО / академический стиль)
        - Применяет нейтральный, профессиональный бизнес-тон
        - Создает документы, готовые к доработке пользователем

        **📊 Создает шаблон финансовой модели в Excel**
        - Универсальный шаблон для финансовых расчетов
        - Четкое разделение между текстовой и числовой частью
        - Готов для заполнения фактическими данными

        **⚡ Экономит время**
        - Сокращает подготовку с дней/недель до минут
        - Стандартизированная документация
        - Снижение риска слабой или нелогичной структуры

        **🎯 Обеспечивает качество**
        - Методология → структура → результат
        - Предсказуемые и воспроизводимые результаты
        - Контролируемое качество выходных документов
        """)

        st.markdown("""
        <div class="feature-box">
        <h4>🔑 Ключевые преимущества</h4>
        <ul>
            <li><strong>Экономия времени:</strong> от дней до минут</li>
            <li><strong>Консистентность:</strong> единая структура всех документов</li>
            <li><strong>Снижение рисков:</strong> проверенная методология</li>
            <li><strong>Гибкость:</strong> легкая адаптация под требования</li>
        </ul>
        </div>
        """, unsafe_allow_html=True)

    with tab2:
        st.markdown("""
        ### Важные ограничения

        #### ❌ Что инструмент НЕ делает:

        **🚫 НЕ строит финансовые модели**
        - Не выполняет финансовые расчеты
        - Не рассчитывает показатели эффективности
        - Не вычисляет NPV, IRR, ROI и др.

        **🚫 НЕ оценивает прибыльность проекта**
        - Не анализирует финансовую жизнеспособность
        - Не дает инвестиционных рекомендаций
        - Не гарантирует успех проекта

        **🚫 НЕ заменяет экспертов**
        - Не заменяет финансовых консультантов
        - Не заменяет юридическую экспертизу
        - Не заменяет отраслевых специалистов
        - Не заменяет бухгалтеров и аудиторов

        **🚫 НЕ принимает решений**
        - Не оценивает целесообразность проекта
        - Не дает рекомендаций по финансированию
        - Не проводит due diligence
        """)

        st.markdown("""
        <div class="warning-box">
        <h4>⚠️ Важное предупреждение</h4>
        <p><strong>Это инструмент для создания структурированной документации.</strong></p>
        <p>Все финансовые решения должны приниматься квалифицированными специалистами
        на основе детального анализа и с учетом всех рисков.</p>
        </div>
        """, unsafe_allow_html=True)

    with tab3:
        st.markdown("""
        ### Финансовая логика и разделение ответственности

        #### 💰 Как работают числа в документах:

        **📄 Word (DOCX) - Текстовая часть:**
        - Все числовые значения являются **структурными заполнителями**
        - Демонстрируют логику и формат представления
        - Показывают примеры расчетов и таблиц
        - **НЕ являются** фактическими финансовыми данными

        **📊 Excel (XLSX) - Источник истины:**
        - Фактические финансовые данные вводятся пользователем
        - Реальные расчеты выполняются в Excel
        - Универсальный шаблон финансовой модели
        - Служит основой для принятия решений

        #### 🔄 Рабочий процесс:

        ```
        1. Генерация → DOCX (структура) + XLSX (шаблон)
        2. Заполнение → Ввод данных в Excel
        3. Расчет → Excel выполняет вычисления
        4. Анализ → Экспертная оценка результатов
        5. Доработка → Корректировка Word под данные
        6. Согласование → Профессиональная проверка
        ```
        """)

        st.markdown("""
        <div class="info-box">
        <h4>📌 Четкое разделение ответственности</h4>
        <ul>
            <li><strong>Word:</strong> структура, логика, описание</li>
            <li><strong>Excel:</strong> данные, расчеты, показатели</li>
            <li><strong>Эксперты:</strong> анализ, оценка, решения</li>
        </ul>
        </div>
        """, unsafe_allow_html=True)

    with tab4:
        st.markdown("""
        ### Целевая аудитория

        #### 👥 Для кого этот инструмент:

        **🏦 Финансовые организации:**
        - Банки и кредитные организации
        - Инвестиционные фонды
        - Микрофинансовые организации

        **💼 Консалтинговые компании:**
        - Бизнес-консультанты
        - Консультанты по стратегии
        - Аналитические команды

        **🚀 Акселераторы и инкубаторы:**
        - Бизнес-акселераторы
        - Корпоративные программы
        - Центры развития предпринимательства

        **📊 Внутренние аналитики:**
        - Корпоративные аналитические отделы
        - Отделы развития бизнеса
        - Инвестиционные комитеты

        #### 🎯 Сценарии использования:

        1. **Быстрая подготовка:** первичный черновик бизнес-плана
        2. **Стандартизация:** единый формат для всех проектов
        3. **Обучение:** примеры структуры для новых сотрудников
        4. **Скрининг:** быстрая оценка идей проектов

        #### 📈 Путь развития продукта:

        ```
        Этап 1: Внутренний инструмент
        Этап 2: Платный инструмент с контролируемым доступом
        Этап 3: B2B функция в существующих системах
        Этап 4: Инфраструктурный компонент бизнес-процессов
        ```
        """)

        st.markdown("""
        <div class="feature-box">
        <h4>🎓 Позиционирование</h4>
        <p><strong>Это НЕ инструмент финансового моделирования и НЕ система принятия решений.</strong></p>
        <p>Это инструмент структурированной документации, обеспечивающий ясность,
        консистентность и эффективность при сохранении четких границ ответственности.</p>
        </div>
        """, unsafe_allow_html=True)


def show_preset_management():
    """Display preset management page"""
    st.markdown('<div class="main-header">Управление Пресетами</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Создавайте и управляйте пользовательскими пресетами</div>', unsafe_allow_html=True)

    # Load presets
    system_presets = load_system_presets()
    user_presets = load_user_presets()

    tab1, tab2, tab3, tab4 = st.tabs([
        "➕ Создать пресет",
        "📝 Редактировать",
        "📦 Мои пресеты",
        "↕️ Импорт/Экспорт"
    ])

    with tab1:
        st.subheader("Создать новый пресет")

        with st.form("create_preset_form"):
            col1, col2 = st.columns(2)

            with col1:
                new_key = st.text_input(
                    "Ключ пресета*",
                    help="Уникальный идентификатор (латиница, без пробелов)",
                    placeholder="my_business"
                )
                business_name = st.text_input(
                    "Название бизнеса*",
                    help="Название вашего бизнеса",
                    placeholder="Моя компания"
                )
                business_type = st.selectbox(
                    "Тип бизнеса*",
                    ["retail", "service", "manufacturing", "healthcare", "education",
                     "technology", "hospitality", "consulting", "other"]
                )

            with col2:
                product = st.text_input(
                    "Продукт/Услуга",
                    placeholder="Описание продукта или услуги"
                )
                customers = st.text_input(
                    "Целевые клиенты",
                    placeholder="Кто ваши клиенты"
                )
                location = st.text_input(
                    "Локация",
                    placeholder="Город, регион"
                )

            pricing = st.text_area(
                "Ценообразование",
                placeholder="Информация о ценах"
            )
            costs = st.text_area(
                "Основные затраты",
                placeholder="Описание затрат"
            )
            team = st.text_area(
                "Команда",
                placeholder="Информация о команде"
            )
            funding = st.text_area(
                "Финансирование",
                placeholder="Требуемые инвестиции"
            )

            submitted = st.form_submit_button("✅ Создать пресет", type="primary", use_container_width=True)

            if submitted:
                if not new_key or not business_name or not business_type:
                    st.error("❌ Заполните обязательные поля (отмечены *)")
                elif not new_key.replace('_', '').isalnum():
                    st.error("❌ Ключ должен содержать только латинские буквы, цифры и подчеркивания")
                elif new_key in system_presets:
                    st.error("❌ Этот ключ используется системным пресетом. Выберите другой ключ.")
                else:
                    preset_data = {
                        "business_name": business_name,
                        "business_type": business_type,
                    }
                    if product:
                        preset_data["product"] = product
                    if customers:
                        preset_data["customers"] = customers
                    if location:
                        preset_data["location"] = location
                    if pricing:
                        preset_data["pricing"] = pricing
                    if costs:
                        preset_data["costs"] = costs
                    if team:
                        preset_data["team"] = team
                    if funding:
                        preset_data["funding"] = funding

                    success, message = create_user_preset(new_key, preset_data)
                    if success:
                        st.success(f"✅ {message}")
                        st.rerun()
                    else:
                        st.error(f"❌ {message}")

    with tab2:
        st.subheader("Редактировать пресет")

        if not user_presets:
            st.info("У вас пока нет пользовательских пресетов. Создайте новый на вкладке 'Создать пресет'.")
        else:
            edit_key = st.selectbox(
                "Выберите пресет для редактирования",
                list(user_presets.keys()),
                format_func=lambda x: f"{x} - {user_presets[x].get('business_name', x)}"
            )

            if edit_key:
                preset_data = user_presets[edit_key].copy()

                with st.form("edit_preset_form"):
                    col1, col2 = st.columns(2)

                    with col1:
                        business_name = st.text_input(
                            "Название бизнеса*",
                            value=preset_data.get("business_name", "")
                        )
                        business_type = st.selectbox(
                            "Тип бизнеса*",
                            ["retail", "service", "manufacturing", "healthcare", "education",
                             "technology", "hospitality", "consulting", "other"],
                            index=["retail", "service", "manufacturing", "healthcare", "education",
                                   "technology", "hospitality", "consulting", "other"].index(
                                preset_data.get("business_type", "other"))
                        )

                    with col2:
                        product = st.text_input(
                            "Продукт/Услуга",
                            value=preset_data.get("product", "")
                        )
                        customers = st.text_input(
                            "Целевые клиенты",
                            value=preset_data.get("customers", "")
                        )
                        location = st.text_input(
                            "Локация",
                            value=preset_data.get("location", "")
                        )

                    pricing = st.text_area(
                        "Ценообразование",
                        value=preset_data.get("pricing", "")
                    )
                    costs = st.text_area(
                        "Основные затраты",
                        value=preset_data.get("costs", "")
                    )
                    team = st.text_area(
                        "Команда",
                        value=preset_data.get("team", "")
                    )
                    funding = st.text_area(
                        "Финансирование",
                        value=preset_data.get("funding", "")
                    )

                    col_btn1, col_btn2 = st.columns(2)
                    with col_btn1:
                        update_submitted = st.form_submit_button("✅ Сохранить изменения", type="primary", use_container_width=True)
                    with col_btn2:
                        delete_submitted = st.form_submit_button("🗑️ Удалить пресет", use_container_width=True)

                    if update_submitted:
                        updated_data = {
                            "business_name": business_name,
                            "business_type": business_type,
                        }
                        if product:
                            updated_data["product"] = product
                        if customers:
                            updated_data["customers"] = customers
                        if location:
                            updated_data["location"] = location
                        if pricing:
                            updated_data["pricing"] = pricing
                        if costs:
                            updated_data["costs"] = costs
                        if team:
                            updated_data["team"] = team
                        if funding:
                            updated_data["funding"] = funding

                        success, message = update_user_preset(edit_key, updated_data)
                        if success:
                            st.success(f"✅ {message}")
                            st.rerun()
                        else:
                            st.error(f"❌ {message}")

                    if delete_submitted:
                        success, message = delete_user_preset(edit_key)
                        if success:
                            st.success(f"✅ {message}")
                            st.rerun()
                        else:
                            st.error(f"❌ {message}")

    with tab3:
        st.subheader("Мои пресеты")

        if not user_presets:
            st.info("У вас пока нет пользовательских пресетов.")
        else:
            for key, data in user_presets.items():
                with st.container():
                    st.markdown(f"""
                    <div class="preset-card preset-card-user">
                    <h4>👤 {data.get('business_name', key)}</h4>
                    <p><strong>Ключ:</strong> {key}</p>
                    <p><strong>Тип:</strong> {data.get('business_type', 'N/A')}</p>
                    </div>
                    """, unsafe_allow_html=True)

                    with st.expander("Подробности"):
                        st.json(data)

    with tab4:
        st.subheader("Импорт / Экспорт пресетов")

        col1, col2 = st.columns(2)

        with col1:
            st.markdown("### 📤 Экспорт")
            st.write("Экспортируйте ваши пользовательские пресеты в YAML файл")

            if not user_presets:
                st.info("Нет пресетов для экспорта")
            else:
                yaml_export = export_presets_to_yaml(user_presets)
                st.download_button(
                    label="⬇️ Скачать мои пресеты (YAML)",
                    data=yaml_export,
                    file_name=f"my_presets_{datetime.now().strftime('%Y%m%d_%H%M%S')}.yaml",
                    mime="text/yaml",
                    use_container_width=True
                )

                with st.expander("Предпросмотр YAML"):
                    st.code(yaml_export, language="yaml")

        with col2:
            st.markdown("### 📥 Импорт")
            st.write("Импортируйте пресеты из YAML файла")

            uploaded_file = st.file_uploader(
                "Выберите YAML файл",
                type=['yaml', 'yml'],
                help="Загрузите файл с пресетами в формате YAML"
            )

            if uploaded_file is not None:
                yaml_content = uploaded_file.read().decode('utf-8')

                with st.expander("Предпросмотр загруженного файла"):
                    st.code(yaml_content, language="yaml")

                presets_to_import, error = import_presets_from_yaml(yaml_content)

                if error:
                    st.error(f"❌ {error}")
                else:
                    st.success(f"✅ Найдено пресетов: {len(presets_to_import)}")

                    # Check for conflicts
                    conflicts = []
                    for key in presets_to_import.keys():
                        if key in user_presets:
                            conflicts.append(key)

                    if conflicts:
                        st.warning(f"⚠️ Конфликты: {', '.join(conflicts)} уже существуют и будут перезаписаны")

                    if st.button("✅ Импортировать пресеты", type="primary"):
                        current_presets = load_user_presets()
                        current_presets.update(presets_to_import)
                        if save_user_presets(current_presets):
                            st.success(f"✅ Импортировано пресетов: {len(presets_to_import)}")
                            st.rerun()
                        else:
                            st.error("❌ Ошибка импорта")


def show_generation_page():
    """Display main generation page"""
    # Check API key
    has_key, source = check_api_key()

    if not has_key:
        st.error("⚠️ API ключ Gemini не найден!")
        st.markdown("""
        Пожалуйста, установите одну из следующих переменных окружения:
        - `GEMINI_API_KEY`
        - `GOOGLE_API_KEY`
        - `GENAI_API_KEY`

        Или добавьте её в файл `.env`:
        ```
        GEMINI_API_KEY=ваш_api_ключ
        ```
        """)
        st.stop()
    else:
        st.sidebar.success(f"✅ API ключ загружен: {source}")

    # Load presets
    system_presets = load_system_presets()
    user_presets = load_user_presets()

    all_presets = {}

    # Add system presets with prefix
    for key, value in system_presets.items():
        all_presets[f"📦 {key}"] = ("system", value)

    # Add user presets with prefix
    for key, value in user_presets.items():
        all_presets[f"👤 {key}"] = ("user", value)

    if not all_presets:
        st.error("Пресеты не найдены. Создайте пользовательский пресет в разделе 'Управление пресетами'.")
        st.stop()

    # Sidebar configuration
    st.sidebar.header("📋 Настройки")

    # Preset selection with grouping
    preset_labels = list(all_presets.keys())

    selected_preset_label = st.sidebar.selectbox(
        "Выберите пресет",
        preset_labels,
        help="📦 = системный пресет, 👤 = ваш пресет"
    )

    preset_type, preset_data = all_presets[selected_preset_label]
    selected_preset = selected_preset_label.split(" ", 1)[1]  # Remove emoji prefix

    # Display preset details
    with st.sidebar.expander("📖 Детали пресета", expanded=False):
        st.write(f"**Тип:** {'Системный' if preset_type == 'system' else 'Пользовательский'}")
        st.write(f"**Бизнес:** {preset_data.get('business_type', 'Н/Д')}")
        st.write(f"**Название:** {preset_data.get('business_name', 'Н/Д')}")
        if preset_data.get('product'):
            st.write(f"**Продукт:** {preset_data.get('product')}")

    st.sidebar.divider()

    # Document options
    st.sidebar.header("📄 Параметры документа")

    title = st.sidebar.text_input(
        "Название бизнес-плана",
        value=preset_data.get('business_name', ''),
        help="Название для DOCX документа"
    )

    location = st.sidebar.text_input(
        "Локация",
        value="Казахстан",
        help="Местоположение для титульной страницы"
    )

    st.sidebar.divider()

    # Output formats
    st.sidebar.header("📊 Форматы вывода")
    generate_docx = st.sidebar.checkbox("Создать DOCX", value=True, help="Документ бизнес-плана")
    generate_xlsx = st.sidebar.checkbox("Создать XLSX шаблон", value=True, help="Финансовый шаблон")

    if not generate_docx and not generate_xlsx:
        st.sidebar.warning("⚠️ Пожалуйста, выберите хотя бы один формат вывода")

    # Main content area
    col1, col2 = st.columns([2, 1])

    with col1:
        st.header("📝 Предпросмотр конфигурации")

        # Preview section
        with st.expander("🔍 Информация о пресете", expanded=True):
            st.json(preset_data)

    with col2:
        st.header("🚀 Генерация")

        st.markdown("""
        <div class="info-box">
        <strong>ℹ️ Что будет создано:</strong><br>
        • 9 комплексных разделов<br>
        • Анализ рынка и финансовые планы<br>
        • Оценка рисков<br>
        • Профессиональное форматирование
        </div>
        """, unsafe_allow_html=True)

        st.markdown("""
        <div class="warning-box">
        <strong>⚠️ Важно:</strong><br>
        Цифры в Word взяты как предположение.<br>
        Все расчеты выполняются пользователем в Excel шаблоне.
        </div>
        """, unsafe_allow_html=True)

        # Generate button
        if st.button("🎯 Сгенерировать бизнес-план", type="primary", use_container_width=True):
            if not generate_docx and not generate_xlsx:
                st.error("Пожалуйста, выберите хотя бы один формат вывода")
            else:
                with st.spinner("Генерация вашего бизнес-плана..."):
                    try:
                        files, output_dir = generate_business_plan(
                            selected_preset,
                            preset_data,
                            generate_docx,
                            generate_xlsx,
                            title,
                            location
                        )

                        # Store in session state for persistence
                        st.session_state.generated_files = files
                        st.session_state.output_dir = output_dir
                        st.session_state.generation_success = True

                    except Exception as e:
                        st.error(f"❌ Ошибка: {str(e)}")
                        st.exception(e)
                        st.session_state.generation_success = False

        # Display download buttons if files were generated (outside the button click block)
        if st.session_state.get("generation_success", False) and st.session_state.get("generated_files"):
            # Success message
            st.markdown(f"""
            <div class="success-box">
            <strong>✅ Успешно!</strong><br>
            Ваш бизнес-план успешно сгенерирован!<br>
            Папка: <code>{st.session_state.output_dir}</code>
            </div>
            """, unsafe_allow_html=True)

            # Download buttons
            st.subheader("📥 Скачать файлы")
            for file_type, file_path in st.session_state.generated_files:
                # Read file content into memory
                if file_path.exists():
                    file_data = file_path.read_bytes()
                    # Determine MIME type
                    if file_type == "DOCX":
                        mime_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    elif file_type == "XLSX":
                        mime_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    else:
                        mime_type = "application/octet-stream"

                    st.download_button(
                        label=f"⬇️ Скачать {file_type}",
                        data=file_data,
                        file_name=file_path.name,
                        mime=mime_type,
                        key=f"download_{file_type}_{file_path.name}",
                        use_container_width=True
                    )

            # Clear button to reset state
            if st.button("🔄 Сгенерировать новый план", use_container_width=True):
                st.session_state.generation_success = False
                st.session_state.generated_files = None
                st.session_state.output_dir = None
                st.rerun()

    # Footer
    st.divider()
    st.markdown("""
    <div style="text-align: center; color: #666; padding: 2rem;">
    <p>💡 <strong>Совет:</strong> Обновите оглавление в Word после открытия DOCX файла</p>
    <p>💰 <strong>Важно:</strong> Все финансовые расчеты выполняются пользователем в Excel шаблоне. Word содержит структуру бизнес плана и цифры, взятые как предположение.</p>
    <p style="font-size: 0.8rem; margin-top: 1rem;">Работает на Google Gemini AI • Создано с помощью Streamlit</p>
    </div>
    """, unsafe_allow_html=True)


def main():
    # Header
    st.markdown('<div class="main-header">📊 Генератор Бизнес-Планов</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Автоматизация подготовки профессиональных бизнес-планов на основе ИИ</div>', unsafe_allow_html=True)

    # Navigation
    page = st.sidebar.radio(
        "Навигация",
        ["🏠 Генерация", "⚙️ Управление пресетами", "ℹ️ О системе"],
        label_visibility="collapsed"
    )

    if page == "ℹ️ О системе":
        show_about_section()
    elif page == "⚙️ Управление пресетами":
        show_preset_management()
    else:
        show_generation_page()


if __name__ == "__main__":
    main()
