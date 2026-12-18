from PIL import Image

def convert_format(input_path, output_path):
    """1. Изменение формата изображения (например, из PNG в JPEG)"""
    with Image.open(input_path) as img:
        # Если сохраняем в JPEG, конвертируем в RGB (убираем прозрачность)
        if output_path.lower().endswith(('.jpg', '.jpeg')):
            img = img.convert('RGB')
        img.save(output_path)
        print(f"Формат изменен. Файл сохранен как: {output_path}")

def make_grayscale(input_path, output_path):
    """2. Превращение изображения в чёрно-белое (оттенки серого)"""
    with Image.open(input_path) as img:
        # Режим 'L' означает Grayscale (оттенки серого)
        grayscale_img = img.convert('L')
        grayscale_img.save(output_path)
        print(f"Картинка стала чёрно-белой: {output_path}")

def replace_color_with_shades(input_path, output_path, target_rgb, replacement_rgb, threshold=50):
    """
    3. Замена цвета с учетом близких оттенков.
    threshold — чувствительность (чем выше, тем больше похожих оттенков заменится).
    """
    with Image.open(input_path) as img:
        img = img.convert('RGBA')  # Работаем в RGBA для точности
        data = img.getdata()
        
        new_data = []
        tr, tg, tb = target_rgb
        rr, rg, rb = replacement_rgb
        
        for item in data:
            # Получаем RGB текущего пикселя (четвертый элемент 'a' — прозрачность)
            r, g, b, a = item
            
            # Проверяем, насколько цвет пикселя близок к целевому (наша формула "расстояния")
            if abs(r - tr) < threshold and abs(g - tg) < threshold and abs(b - tb) < threshold:
                # Меняем цвет, сохраняя оригинальную прозрачность пикселя
                new_data.append((rr, rg, rb, a))
            else:
                new_data.append(item)
                
        img.putdata(new_data)
        img.save(output_path)
        print(f"Цвет изменен с учетом оттенков: {output_path}")

# --- ПРИМЕР ИСПОЛЬЗОВАНИЯ ---
if __name__ == "__main__":
    # Название вашего исходного файла
    source_file = "shinku.jpg" 
    
    # 1. Меняем формат из PNG в JPG
    # convert_format(source_file, "result_format.jpg")
    
    # 2. Делаем черно-белым
    make_grayscale(source_file, "result_gray.png")
    
    # 3. Заменяем цвет (например, ищем красный (255, 0, 0) и меняем на синий (0, 0, 255))
    # threshold=60 позволяет зацепить темно-красный, светло-красный и т.д.
    """
    replace_color_with_shades(
        input_path=source_file, 
        output_path="result_color.png", 
        target_rgb=(255, 0, 0), 
        replacement_rgb=(0, 0, 255), 
        threshold=60
    )
    """
    print("Успех✅🚀")
