# AI Film Factory Sandbox

[![English](https://img.shields.io/badge/Language-English-blue)](README.md) [![Русский](https://img.shields.io/badge/Язык-Русский-red)](README.ru.md)

---

## Описание проекта

AI Film Factory Sandbox — это инструмент с использованием ИИ для автоматической генерации комиксов и сценарных материалов. Проект позволяет создавать визуальные элементы для историй, используя нейросетевые модели и специализированные алгоритмы.

## Быстрый старт

1. Подготовьте черновик сценария в формате Markdown (см. `drafts/`)
2. Определите персонажей и их описания в `database/characters/`
3. Запустите полный пайплайн:
   ```bash
   python pipeline/server.py --stage all
   ```
4. Результаты сохраняются в `storyboard/shots/{episode}/`

## CLI Команды

### Полный пайплайн

```bash
# Запустить все 4 стадии (по умолчанию)
python pipeline/server.py --stage all

# Запустить стадии 1-3 только (пауза для ревью редактора)
python pipeline/server.py --stage 1-3

# Возобновить рендеринг после ревью
python pipeline/server.py --stage 4

# Пропустить ревью, рендерить сразу
python pipeline/server.py --stage 4 --no-pause

# Запустить конкретную стадию
python pipeline/server.py --stage 1    # Только анализ
python pipeline/server.py --stage 2    # Только детализация
python pipeline/server.py --stage 3    # Только сборка промптов
python pipeline/server.py --stage 4    # Только рендеринг
```

### Сокращения

```bash
# Только рендеринг (алиас для --stage 4 --no-pause)
python pipeline/server.py --comfy

# Использовать конкретный файл черновика
python pipeline/server.py --stage all --draft my_scenario.md
```

### Управление кадрами

```bash
# Проверка здоровья: сверить анализ с файлами кадров на диске
python pipeline/server.py --checkhealth
python pipeline/server.py --checkhealth --episode epizod_1

# Проверка и восстановление: сканировать кадры по статусу, авто-пересобрать
python pipeline/server.py --checkup
python pipeline/server.py --checkup --episode epizod_1
```

### Инициализация эпизода

```bash
# Создать .json файлы кадров из анализа
python scripts/init_episode_shots.py
python scripts/init_episode_shots.py --draft ideas_test
python scripts/init_episode_shots.py --status rebuild  # Пометить все как требующие пересборки
```

## Модель статусов кадров

Каждый кадр имеет поле `status`:

| Статус | Значение |
|--------|----------|
| `complete` | Кадр полностью готов (промпт + изображение) |
| `rebuild` | Требуется перегенерация промпта (изображение сохраняется) |
| `regenerate` | Требуется перегенерация изображения (промпт сохраняется) |
| `recreate` | Полная пересборка (промпт + изображение) |

### Жизненный цикл

```
[анализ] → Стадия 1-2 → [кадры без промптов]
    ↓
Стадия 3 (промпт) → [кадры с final_prompt, статус=complete]
    ↓
Стадия 4 (рендер) → [кадры с изображением, статус=complete]
    ↓
Ревью редактора → --checkup → rebuild/regenerate по необходимости
```

## Структура проекта

```
AI_Film_Factory_Sandbox/
├── drafts/                     # Черновики сценария (.md)
├── database/                   # База данных персонажей и локаций
├── storyboard/                 # Результаты генерации
│   └── shots/                  #   .json (канонический) + .md (карточки Obsidian)
├── storyboards/                # Obsidian .canvas файлы
├── prompts/                    # Правила и шаблоны промптов
├── pipeline/                   # Основной код
│   ├── server.py               #   CLI оркестратор
│   ├── shot_serializer.py      #   Чтение/запись JSON + ShotStatus
│   ├── shot_manager.py         #   rebuild/regenerate/recreate/checkup
│   ├── prompt_builder.py       #   7-блочный сборщик промптов
│   ├── prompt_validator.py     #   Слой валидации
│   ├── prompt_adapter.py       #   Контролируемый словарь
│   ├── comfy_client.py         #   Клиент ComfyUI + retry
│   ├── stages/                 #   Стадии пайплайна 1-4
│   └── ...
├── scripts/                    # Вспомогательные скрипты
│   └── init_episode_shots.py   #   Инициализация .json из анализа
├── tests/                      # Тесты (9 тестов)
├── skills/                     # Системные промпты агентов/моделей
├── config/                     # Конфигурация
├── docs/                       # Документация
└── PROJECT_MATRIX.md           # Полный справочник проекта
```

## Ключевые возможности

- **Автоматический анализ сценария** — LLM-разбор сценария на кадры
- **7-блочная архитектура промпта** — Сцена, Персонажи, Композиция, Камера, Локация, Стиль, Освещение
- **Слой валидации** — Проверка охвата персонажей, отсутствие смешанных языков, контролируемый словарь
- **Генерация изображений** — ComfyUI с WebSocket таймаутом + retry (3 попытки, экспоненциальная задержка)
- **Управление статусами кадров** — rebuild/regenerate/recreate отдельных кадров
- **Ревью редактора** — Пауза перед рендерингом, утверждение в Obsidian, возобновление
- **VRAM менеджмент** — Автоматическая очистка памяти GPU между кадрами

## Архитектура промпта (7-блочная структура)

```
[Scene Action]:        Что происходит в сцене
[Character Definitions]: Персонаж: описание (без префикса "character:")
[Composition]:         Кадрирование и расположение
[Camera]:              Тип плана из контролируемого словаря
[Location]:            Одна строка
[Style]:               Только из Style Profile
[Lighting]:            Только одна схема
```

Валидация проверяет:
- Каждый персонаж в `main_characters` имеет описание в `CharacterRegistry`
- Отсутствие префикса `character:` в выводе
- Отсутствие смешанной кириллицы/латиницы в одной концепции
- Отсутствие конфликтующих типов планов / освещения / камеры
- Отсутствие художественного мусора вне разрешённых блоков

## Системные требования

- Python 3.8+
- ComfyUI (для генерации изображений)
- LM Studio (для работы с LLM)
- CUDA-совместимый GPU (рекомендуется)

## Связанные файлы

- `PROJECT_MATRIX.md` — Полный справочник проекта (модули, архитектура, CLI)
- `config/config.json` — Конфигурация пайплайна
- `ToDo.md` — Трекер задач

## Лицензия

Этот проект является экспериментальным и не имеет лицензии.