import json
import os

class CanvasGenerator:
    def __init__(self, card_width=400, card_height=300, gap_x=100, gap_y=50, columns=6, row_gap=200):
        self.card_width = card_width
        self.card_height = card_height
        self.gap_x = gap_x
        self.gap_y = gap_y
        self.columns = columns    # Количество кадров в одной строке сетки
        self.row_gap = row_gap    # Дополнительный зазор между строками раскадровки
        
    def generate_storyboard(self, shots_list, output_path, analysis_md_path=None):
        """
        shots_list: список кадров от бэкенда
        output_path: путь к .canvas файлу
        analysis_md_path: опциональный путь к .md файлу с полным анализом LLM
        """
        nodes = []
        edges = []
        
        # Если есть файл анализа — добавляем его как отдельную ноду в начале
        if analysis_md_path:
            analysis_node_id = "node_analysis"
            nodes.append({
                "id": analysis_node_id,
                "type": "file",
                "file": analysis_md_path,
                "x": 10,
                "y": 10,
                "width": 600,
                "height": 400
            })
            # Если есть хотя бы один кадр — связываем анализ с первым кадром
            if shots_list:
                first_sid = shots_list[0].get("shot_id")
                if first_sid:
                    edges.append({
                        "id": "edge_analysis_to_first",
                        "fromNode": analysis_node_id,
                        "fromSide": "bottom",
                        "toNode": f"node_md_{first_sid}",
                        "toSide": "left"
                    })
        
        for index, shot in enumerate(shots_list):
            sid = shot.get("shot_id")
            
            # Пути берутся из данных shot (переданы из server.py с правильной нумерацией эпизода)
            md_obsidian_path = shot.get("md_path", f"AI_Film_Factory_Sandbox/03_Shots/shot_{sid}.md")
            img_obsidian_path = shot.get("img_path", f"AI_Film_Factory_Sandbox/03_Shots/shot_{sid}_lineart.jpg")
            
            md_node_id = f"node_md_{sid}"
            img_node_id = f"node_img_{sid}"
            
            # --- РАСЧЕТ СЕТКИ ---
            # Вычисляем текущую строку и столбец для кадра
            col_index = index % self.columns
            row_index = index // self.columns
            
            # Координата X зависит только от номера колонки
            current_x = 10 + col_index * (self.card_width + self.gap_x)
            
            # Координата Y для текстовой карточки учитывает высоту ВСЕЙ строки 
            # (высота текста + gap_y + высота картинки + row_gap между рядами)
            full_row_height = (self.card_height * 2) + self.gap_y + self.row_gap
            current_y = row_index * full_row_height
            
            # --- 1. Карточка текста (.md) ---
            nodes.append({
                "id": md_node_id,
                "type": "file",
                "file": md_obsidian_path,
                "x": current_x,
                "y": current_y,
                "width": self.card_width,
                "height": self.card_height
            })
            
            # --- 2. Картинка кадра (.jpg) ---
            # Смещается строго под свою текстовую карточку
            img_y = current_y + self.card_height + self.gap_y
            nodes.append({
                "id": img_node_id,
                "type": "file",
                "file": img_obsidian_path,
                "x": current_x,
                "y": img_y,
                "width": self.card_width,
                "height": self.card_height
            })
            
            # --- 3. Связи (Edges) ---
            # Вертикальная стрелка: Текст -> Картинка (внутри кадра)
            edges.append({
                "id": f"edge_internal_{sid}",
                "fromNode": md_node_id,
                "fromSide": "bottom",
                "toNode": img_node_id,
                "toSide": "top"
            })
            
            # Горизонтальная стрелка: от предыдущего кадра к текущему (Таймлайн)
            # Связываем, только если мы не на старте новой строки сетки
            if col_index > 0 and index > 0:
                prev_sid = shots_list[index - 1].get("shot_id")
                edges.append({
                    "id": f"edge_timeline_{prev_sid}_to_{sid}",
                    "fromNode": f"node_md_{prev_sid}",
                    "fromSide": "right",
                    "toNode": md_node_id,
                    "toSide": "left"
                })
            # Если это первый кадр новой строки (перенос), связываем его с последним кадром предыдущей строки
            elif col_index == 0 and index > 0:
                prev_sid = shots_list[index - 1].get("shot_id")
                edges.append({
                    "id": f"edge_line_wrap_{prev_sid}_to_{sid}",
                    "fromNode": f"node_md_{prev_sid}",
                    "fromSide": "bottom", # Стрелка пойдет от старого кадра вниз-наискосок к новому ряду
                    "toNode": md_node_id,
                    "toSide": "top"
                })
            
        canvas_data = {
            "nodes": nodes,
            "edges": edges
        }
        
        # Сохранение холста
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(canvas_data, f, ensure_ascii=False, indent=2)
            
        print(f"[+] Сгенерирован холст-сетка ({self.columns} колонок): {output_path} (Кадров: {len(shots_list)})")