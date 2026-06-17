from pipeline.character_registry import CharacterRegistry
reg = CharacterRegistry('.')
print('Kraker  ->', bool(reg.get_character_description('Kraker')))
print('Kracker ->', bool(reg.get_character_description('Kracker')))
print('Kreker  ->', bool(reg.get_character_description('Kreker')))
print('kraker  ->', bool(reg.get_character_description('kraker')))
print('kracker ->', bool(reg.get_character_description('kracker')))
print('крэкер  ->', bool(reg.get_character_description('крэкер')))
print('list first chars:', sorted(reg.list_characters())[:20])
