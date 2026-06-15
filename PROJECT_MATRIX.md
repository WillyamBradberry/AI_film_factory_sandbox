# AI Film Factory Project Matrix

## Новая структура (рефакторинг 06.2026)

```
AI_Film_Factory_Sandbox/
├── README.md
├── README.ru.md
├── PROJECT_MATRIX.md
├── ToDo.md
├── drafts/              # Черновики сценариев
├── database/            # База персонажей/локаций
│   ├── characters/      #   персонажи (descriptions/, attachments/, character-sheet/)
│   └── locations/       #   локации
├── shots/               # Выход: сгенерированные кадры
├── storyboards/         # Сториборды .canvas
├── prompts/             # Правила и шаблоны промптов
│   ├── model_guides/    #   правила для разных моделей
│   ├── styles/          #   стили
│   └── templates/       #   шаблоны сцен
├── skills/              # Единый каталог скиллов
│   ├── agents/          #   агентские системные промпты (director, writer)
│   ├── models/          #   модельные скиллы (Gemini, GPT)
│   └── shared/          #   общие правила
├── pipeline/            # ОСНОВНОЙ КОД
│   ├── server.py              # Оркестратор пайплайна (4 этапа)
│   ├── server_utils.py        # Общие утилиты
│   ├── stages/                # Этапы пайплайна (новое)
│   │   ├── stage_analysis.py  #   Этап 1: анализ сценария
│   │   ├── stage_detail.py    #   Этап 2: детализация кадров
│   │   ├── stage_prompt.py    #   Этап 3: сборка промптов
│   │   └── stage_render.py    #   Этап 4: рендеринг ComfyUI
│   ├── director_agent.py      # Режиссёрский агент
│   ├── prompt_builder.py      # Сборщик промптов
│   ├── ai_provider.py         # Абстракция LLM
│   ├── comfy_client.py        # Клиент ComfyUI + workflow загрузка
│   ├── lm_studio_client.py    # Клиент LM Studio
│   ├── model_unloader.py      # Управление VRAM
│   ├── canvas_layout.py       # Генератор Obsidian Canvas
│   ├── prompt_rules.py        # Система правил промптов
│   ├── style_loader.py        # Загрузка стилей
│   ├── load_prompt.py         # Загрузка промптов из MD
│   ├── md2json.py             # MD → JSON конвертер
│   ├── reference_manager.py   # Работа с карточками персонажей
│   └── character_registry.py  # Реестр персонажей
├── tests/               # ВСЕ тесты
├── templates/           # Шаблоны воркфлоу
├── config/              # Конфиги (config.json, project_config.json)
├── docs/                # Документация (guides/, plans/, specs/, tasks/)
├── scripts/             # Скрипты-утилиты
└── static/              # Статика
```

## Ключевые модули

- `pipeline/server.py` — оркестратор пайплайна (`run_pipeline`), вызывает 4 этапа
- `pipeline/stages/` — модульные этапы пайплайна
- `pipeline/stage_analysis.py` — Этап 1: анализ сценария через DirectorAgent
- `pipeline/stage_detail.py` — Этап 2: валидация кадров, сохранение анализа
- `pipeline/stage_prompt.py` — Этап 3: сборка промптов через PromptBuilder
- `pipeline/stage_render.py` — Этап 4: рендеринг изображений через ComfyUI
- `pipeline/server_utils.py` — общие утилиты (extract_title, sanitize_filename, etc.)
- `pipeline/director_agent.py` — анализ сценария и подготовка раскадровки
- `pipeline/prompt_builder.py` — сборка финальных промптов
- `pipeline/comfy_client.py` — генерация графики + загрузка workflow + инъекция референсов
- `pipeline/lm_studio_client.py` — работа с LLM через LM Studio API
- `pipeline/model_unloader.py` — выгрузка моделей из VRAM
- `pipeline/ai_provider.py` — абстракция для работы с LLM / Gemini / LM Studio
- `pipeline/character_registry.py` — реестр персонажей и монстров
- `pipeline/reference_manager.py` — работа с карточками и референсами

## Как искать нужные функции

1. Начните с этого файла для быстрого определения файла.
2. Откройте нужный файл в `pipeline/` и ищите класс или функцию по имени.
3. Для поиска по всему проекту используйте:
   - `class DirectorAgent`
   - `def generate_image`
   - `def ensure_gpu_free`
   - `def run_pipeline`

## Контекст использования

- Пайплайн: `pipeline/server.py` → вызывает 4 этапа из `pipeline/stages/`
- Каждый этап независимо вызываемый для отладки
- `ComfyUIClient` — генерация графики, загрузка workflow, инъекция промптов/референсов
- `LMStudioClient` / `AIProvider` — доступ к LLM
- Все системные промпты вынесены в `skills/` (внешние .md файлы)

---

 [[ToDo-bak1]] — документ с задачами по рефакторингу и структуре навыков