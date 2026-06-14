# Указать конкретный черновик
python test_text_gen.py --draft KP_comicbook_Epizode1.md

# Отключить reasoning (экономит токены)
python test_text_gen.py --no-reasoning

# Указать провайдер
python test_text_gen.py --provider gemini
python test_text_gen.py --provider lm_studio

# Комбинировать
python test_text_gen.py --draft my_draft.md --no-reasoning --provider lm_studio
