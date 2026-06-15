
Изменить логику PromptBuilder. 
Сейчас он вставляет Character Description целиком из темплейта. Это неправильный подход.

Сделать слой дополнительного анализа PromptAdapter либо изменить конструирование промпта в 
stage_prompt.py
для 
director_agent.py

Задача:
- при окончательной сборкой промпта для каждого кадра адаптивно: 
	убирать / добавлять из описания персонажа  детали на основе  композиции (супер-крупный план, крупный план, средний план, дальний план, сверх-дальний план). 
	Например:
		если в кадр не попадают ботинки, их не должно быть в финальном промпте. И наоборот, если в кадре видно ноги, то описание ботинок должно присутствовать из description.
		Сверх-крупный план: здесь нужно описать только лицо, глаза и волосы, описания одежды и props не нужны.
	
- Если в сюжете не присутствуют монстры - убрать их описания полностью.
  
- Не выдумывать и не добавлять новых персонажей, убрать конфликт например:
	  Кадр [[[shot_18]]] в сюжете присутствует только одна девочка - Лара.
	  но промпт добавляет и Лару и ещё одну абстрактную босую девочку. В итоге на изображении их две.
	  Но по сюжету это одна девочка которая и есть Лара, а не вторая девочка. 
	  
- полностью убрать конфликты появления в сцене гибридов (если не указано в ценарии прямо).
	 Например мутант - гибрид собаки и человека. Запрет в правилах есть, 
	 но он не соблюдается из--за сборки финального промпта из кусков без анализа.
	 
-  Проверить и учесть, правила построения промпта  разные для разных моделей Flux2 / SDXL:
```
  "prompt_rule_sets": {
    "flux2_klein": "AI_Film_Factory_Sandbox/prompts/model_guides/Rules for FLUX.2-Klein-9B-FP8.md",
    "SDXL": "AI_Film_Factory_Sandbox/prompts/model_guides/Rules for SDXL.md"
  },
```


Проанализировать и проверить файлы на конфликты

	AI_Film_Factory_Sandbox/prompts/model_guides
	AI_Film_Factory_Sandbox/skills/models

---

Пример дополнительных правил, блок вставлен в файл 
[[Rules for FLUX.2-Klein-9B-FP8.md]]

```

SHOT-SENSITIVE CHARACTER DESCRIPTION

Character descriptions must be filtered by visible body area.

Close-up:  
head, face, neck, shoulders only.

Medium shot:  
head, torso, visible equipment only.

American shot:  
head, torso, belt, upper legs.

Full body:  
full outfit description.

Never describe clothing or equipment outside the visible frame.
```

Эти правила надо оптимизировать и разместить в нужном темплейте (возможно  не внутри Rules for FLUX.2-Klein-9B-FP8.md)

---

Формат свойства файла stage_render.py
reference_images:
  - "[[database\characters\character-sheet\Kreker.jpeg]]"
мной изменён на reference_images:
  - "[[Kreker.jpeg]]"
этот формат не менять

---

Убрать дублирование translit_table = {
из
character_registry.py
director_agent.py

Перенести в темплейт

---

Раздели этот список на пошаговые задачи по рефакторингу.
Задачи дожны быть короткие, умещаться в контекст для 
qwen3-coder-30b-a3b-instruct (32k tokens) / qwen3.6-35b-a3b (64-120к tokens)

чтобы при модель могла начать с любого места и не потеряла связанность.


