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
│   ├── server.py              # Точка входа пайплайна
│   ├── director_agent.py      # Режиссёрский агент
│   ├── prompt_builder.py      # Сборщик промптов
│   ├── ai_provider.py         # Абстракция LLM
│   ├── comfy_client.py        # Клиент ComfyUI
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

- `pipeline/server.py` — основной запуск пайплайна (`run_pipeline`)
- `pipeline/director_agent.py` — анализ сценария и подготовка раскадровки
- `pipeline/prompt_builder.py` — сборка финальных промптов
- `pipeline/comfy_client.py` — генерация графики через ComfyUI + VRAM-менеджмент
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

- Пайплайн запускается через `pipeline/server.py`
- `ComfyUIClient` отвечает за генерацию графики и VRAM-менеджмент
- `LMStudioClient` / `AIProvider` — доступ к LLM
- Рефакторинг выполнен: старые каталоги `app/`, `01_Drafts`, `02_Database`, `03_Shots`, `04_Storyboards`, `05_Prompt_Rules`, `06_skills` заменены на новую структуру

---

 [[ToDo.md]] — документ с задачами по рефакторингу и структуре навыков