import telebot
from telebot import types
import requests
import vk
import os
import base64
import vk_api
import json
from datetime import datetime
import time
# ========== ДЛЯ RENDER ==========
from flask import Flask, request
import threading
import os
from dotenv import load_dotenv


'''
Заметки
серверный бот
данные через env

последний токен получен через https://vkhost.github.io/
страница для получения access token - его надо вставить в двух местах кода
https://oauth.vk.com/authorize?client_id=АЙДИ ПРИЛОЖЕНИЯ&display=page&redirect_uri=https://oauth.vk.com/blank.html&scope=wall,photos,offline&response_type=token&v=5.131

страница  приложния, где можновзять ID приложения для токена - приложение post1
https://dev.vk.com/ru/admin/apps-list
'''

# ============================================================
# 🔧 ПЕРЕМЕННЫЕ ОКРУЖЕНИЯ ДЛЯ RENDER
# ============================================================
import os

# TELEGRAM TOKEN
token_tg = os.getenv('TELEGRAM_TOKEN')
if not token_tg:
    raise Exception("❌ TELEGRAM_TOKEN не найден! Добавь в Environment Variables на Render")

# VK TOKEN
token = os.getenv('VK_TOKEN')
if not token:
    raise Exception("❌ VK_TOKEN не найден! Добавь в Environment Variables на Render")

# ID группы (с минусом для группы)
group_id_str = os.getenv('VK_GROUP_ID')
if not group_id_str:
    raise Exception("❌ VK_GROUP_ID не найден! Добавь в Environment Variables на Render")
id = int(group_id_str)

# Личный ID для режима "личная стена"
personal_id_str = os.getenv('VK_USER_ID')
if not personal_id_str:
    raise Exception("❌ VK_USER_ID не найден! Добавь в Environment Variables на Render")
VK_USER_ID = int(personal_id_str)

# ID канала для логов
chat_id = os.getenv('CHAT_ID')
if not chat_id:
    raise Exception("❌ CHAT_ID не найден! Добавь в Environment Variables на Render")
#========================================================================
params = {
 'v': '5.154',# версия vk api надо проверять актульность
 'access_token': token,
 'owner_id': id, #если нужно выкладывать в паблик параметр должен быть отрицательным
## 'message': message, # сообщение
 'friends_only': 0,
 'from_group': 1,
## 'attachments':attachments # картинка
}

# Хранилище выбора пользователя (временное, в памяти)
user_choice = {}  # {chat_id: {'mode': 'group'/'personal', 'owner_id': -84524382/336407119}}

def mode_keyboard():
    keyboard = types.InlineKeyboardMarkup(row_width=2)
    btn_group = types.InlineKeyboardButton("👥 Группа", callback_data='mode_group')
    btn_personal = types.InlineKeyboardButton("👤 Личная", callback_data='mode_personal')
    keyboard.add(btn_group, btn_personal)
    return keyboard

def main_menu_keyboard():
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    btn_post = types.KeyboardButton("📝 Новый пост")
    btn_delete = types.KeyboardButton("🗑 Удалить пост")
    btn_delete_period = types.KeyboardButton("📆 Удалить за период")
    btn_status = types.KeyboardButton("ℹ Статус")
    btn_mode = types.KeyboardButton("🔄 Сменить режим")
    btn_help = types.KeyboardButton("❓ Помощь")
    
    keyboard.add(btn_post, btn_delete)
    keyboard.add(btn_delete_period, btn_status)
    keyboard.add(btn_mode, btn_help)
    return keyboard

def cancel_keyboard():
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn_cancel = types.KeyboardButton("❌ Отмена")
    keyboard.add(btn_cancel)
    return keyboard
#======================================================================



# Получаем токен бота из вашего аккаунта Telegram
bot = telebot.TeleBot(token_tg)

def delete_posts_by_period(params, start_date, end_date, max_posts=1000, chat_id=None):
    '''Удаление постов за период (даты в формате YYYY-MM-DD)'''
    
    # Проверяем, выбран ли режим
    if chat_id not in user_choice:
        return "❌ Сначала выберите режим командой /start или /mode"
    
    choice = user_choice[chat_id]
    
    session = requests.Session()
    params_copy = {
        'v': '5.154',
        'access_token': choice['token'],
        'owner_id': choice['owner_id'],
        'count': 100
    }
    
    deleted_count = 0
    offset = 0
    
    try:
        posts_processed = 0
        while posts_processed < max_posts:
            params_copy['offset'] = offset
            response = session.post('https://api.vk.com/method/wall.get', params=params_copy).json()
            
            if 'error' in response:
                return f"Ошибка API: {response['error']['error_msg']}"
            
            posts = response['response']['items']
            if not posts:
                break
                
            posts_deleted_in_batch = 0
            for post in posts:
                if posts_processed >= max_posts:
                    break
                    
                posts_processed += 1
                post_date = post['date']
                post_date_str = datetime.fromtimestamp(post_date).strftime('%Y-%m-%d')
                
                print(f"Проверяю пост ID: {post['id']}, дата: {post_date_str}")
                
                if start_date <= post_date_str <= end_date:
                    print(f"  → ПОПАДАНИЕ! Удаляю пост {post['id']}")
                    del_params = {
                        'v': '5.154',
                        'access_token': choice['token'],
                        'owner_id': choice['owner_id'],
                        'post_id': post['id']
                    }
                    del_response = session.post('https://api.vk.com/method/wall.delete', params=del_params).json()
                    
                    if del_response.get('response') == 1:
                        deleted_count += 1
                        posts_deleted_in_batch += 1
                        print(f"  ✓ Удален пост {post['id']} от {post_date_str}")
                        time.sleep(1)
            
            # Увеличиваем offset только если не было удалений в этой пачке
            if posts_deleted_in_batch == 0:
                offset += 100
            else:
                print(f"  ℹ Были удаления, проверяю следующие посты без смещения offset")
            
            if len(posts) < 100 or posts_processed >= max_posts:
                break
                
        return f"✅ Удалено постов за период {start_date} - {end_date}: {deleted_count}"
        
    except Exception as e:
        return f"❌ Ошибка при удалении: {str(e)}"

def place_post(text,image,message):
    '''размещение поста '''
    chat_id = message.chat.id
    
    # Проверяем, выбран ли режим
    if chat_id not in user_choice:
        bot.send_message(chat_id, "❌ Сначала выберите режим командой /start или /mode")
        return
    
    choice = user_choice[chat_id]
    
    # Определяем параметр from_group (1 - от группы, 0 - от имени пользователя)
    from_group = 1 if choice['mode'] == 'group' else 0
    
    params = (
        ('v', '5.154'),
        ('access_token', choice['token']),
        ('owner_id', choice['owner_id']),
        ('message', text),
        ('friends_only', 0),
        ('from_group', from_group),
        ('attachments', image)
    )
    
    # Запрос к API VK
    session = requests.Session()
    response = session.post('https://api.vk.com/method/wall.post', params=params).json()

    # Проверка статуса ответа
    if not response['response']:
        raise Exception('Ошибка при публикации поста: ', response['error']['error_msg'])

    # Нахождение номера поста
    post_id = response['response']['post_id']
    

    print(f" Пост номер : {post_id} опубликован")
    bot.send_message(message.chat.id,f" Пост номер : {post_id} опубликован")



def edit_posts(post):
    '''Режим редактирования постов'''
    session = requests.Session()
    params['comment_id'] = post # задаем post id в параметрах

    message = 'New text'
    params['message'] = message # задаем новый message для поста из inputa
##    params = {
##    'post_id': post,
##    'message': json.dumps({'content_type': 'text', 'body': message})
##}

    try:
        response = session.post('https://api.vk.com/method/wall.editComment?', params=params).json()
        if str(response['response']['post_id']) == post:
            print(f'Пост {post} отредактирован')
        else:
            print('Что-то пошло не так')
    except:
        pass
    
def delete_posts(params, post, message):
    '''Удаление поста'''
    chat_id = message.chat.id
    
    # Проверяем, выбран ли режим
    if chat_id not in user_choice:
        return "❌ Сначала выберите режим командой /start или /mode"
    
    choice = user_choice[chat_id]
    
    session = requests.Session()
    local_params = {
        'v': '5.154',
        'access_token': choice['token'],
        'owner_id': choice['owner_id'],
        'post_id': post
    }
    
    try:
        response = session.post('https://api.vk.com/method/wall.delete', params=local_params).json()
        if response.get('response') == 1:
            result = f'✅ Пост {post} удален'
        else:
            result = f'❌ Ошибка: {response.get("error", {}).get("error_msg", "Неизвестная ошибка")}'
    except Exception as e:
        result = f"❌ Ошибка: {str(e)}"
    
    return result
        
def upload_image(file,message):
    '''загрузка картинок на сервер ВК'''
    # Получаем ID группы из переменных (без минуса)
    group_id_for_upload = abs(id)
    
    api_vk = vk.API(access_token=token, v=5.154)
    upload_url = api_vk.photos.getWallUploadServer(group_id=group_id_for_upload, v=5.154)['upload_url']
    
    files = {'file': ('test.jpg', file)}
    response = requests.post(upload_url, files=files)
    
    if response.ok:
        save_wall_photo = api_vk.photos.saveWallPhoto(
            group_id=group_id_for_upload,
            v=5.154,
            photo=response.json()['photo'],
            server=response.json()['server'],
            hash=response.json()['hash']
        )
        savedphoto = 'photo' + str(save_wall_photo[0]['owner_id']) + '_' + str(save_wall_photo[0]['id'])
        return savedphoto
    else:
        bot.send_message(message.chat.id, f"Ошибка при загрузке: {response.status_code}")
        return None


@bot.message_handler(commands=['start'])
def start_command(message):
    keyboard = mode_keyboard()
    bot.send_message(
        message.chat.id,
        '👋 Привет! Я бот для работы с ВК.\n\n'
        '👇 **Выберите куда публиковать:**',
        reply_markup=keyboard,
        parse_mode='Markdown'
    )

@bot.message_handler(commands=['mode'])
def change_mode(message):
    keyboard = mode_keyboard()
    bot.reply_to(
        message,
        'Выберите режим работы:',
        reply_markup=keyboard
    )    

@bot.message_handler(commands=['status'])
def status_command(message):
    chat_id = message.chat.id
    
    if chat_id in user_choice:
        mode = user_choice[chat_id]['mode']
        owner_id = user_choice[chat_id]['owner_id']
        
        if mode == 'group':
            status_text = f"✅ **Текущий режим:** ГРУППА\n👥 ID группы: `{abs(owner_id)}`"
        else:
            status_text = f"✅ **Текущий режим:** ЛИЧНАЯ СТЕНА\n👤 Ваш ID: `{owner_id}`"
    else:
        status_text = "❌ Режим не выбран. Используйте /start или /mode"
    
    bot.reply_to(message, status_text, parse_mode='Markdown')

@bot.message_handler(commands=['post','1','публиковать'])
def post_command(message):
    bot.reply_to(message, "Введите текст поста:")  
    bot.register_next_step_handler(message, get_input_text)
    


def get_input_text(message):
    if message.text == "❌ Отмена":
        bot.send_message(message.chat.id, "❌ Ввод отменен", reply_markup=main_menu_keyboard())
        return
        
    global text
    text = message.text
    bot.send_message(message.chat.id, 'Отлично! Теперь пришлите мне картинку.', reply_markup=cancel_keyboard())
    bot.register_next_step_handler(message, process_picture)


def process_picture(message):
    if message.text == "❌ Отмена":
        bot.send_message(message.chat.id, "❌ Ввод отменен", reply_markup=main_menu_keyboard())
        return

    if message.photo:
        file_info = bot.get_file(message.photo[-1].file_id)
        downloaded_file = bot.download_file(file_info.file_path)
        src = 'data:image/jpg;base64,' + base64.b64encode(downloaded_file).decode('utf-8')

##        print('получил фото')
##        bot.send_message(message.chat.id, 'Вы прислали картинку. Пост опубликован: ')

        # Загружаем изображение на сервер ВКонтакте
        attach = upload_image(downloaded_file,message)
        place_post(text,attach,message)
        
        # Возвращаем главное меню после публикации
        bot.send_message(message.chat.id, "✅ Готово! Возвращаю в меню.", reply_markup=main_menu_keyboard())

    else:
        bot.send_message(message.chat.id, '❌ Вы не прислали картинку. Попробуйте еще раз или нажмите Отмена:', reply_markup=cancel_keyboard())
        bot.register_next_step_handler(message, process_picture)

@bot.message_handler(commands=['delete','2','удалить'])
def start_command(message):
    bot.reply_to(message, "Введите номер  поста для удаления 5 цифр:")  
    bot.register_next_step_handler(message, get_input_text_for_del)
    
def get_input_text_for_del(message):
    if message.text == "❌ Отмена":
        bot.send_message(message.chat.id, "❌ Ввод отменен", reply_markup=main_menu_keyboard())
        return
        
    result = delete_posts(params, message.text, message)
    bot.send_message(message.chat.id, result, reply_markup=main_menu_keyboard())


@bot.message_handler(commands=['delete_period', 'удалить_период'])
def delete_period_command(message):
    bot.reply_to(message, "Введите начальную дату (ГГГГ-ММ-ДД):")  
    bot.register_next_step_handler(message, get_start_date)
    
def get_start_date(message):
    if message.text == "❌ Отмена":
        bot.send_message(message.chat.id, "❌ Ввод отменен", reply_markup=main_menu_keyboard())
        return
        
    global start_date
    start_date = message.text
    bot.send_message(message.chat.id, "Введите конечную дату (ГГГГ-ММ-ДД):", reply_markup=cancel_keyboard())
    bot.register_next_step_handler(message, get_end_date)
    
def get_end_date(message):
    if message.text == "❌ Отмена":
        bot.send_message(message.chat.id, "❌ Ввод отменен", reply_markup=main_menu_keyboard())
        return
        
    end_date = message.text
    chat_id = message.chat.id
     # Отправляем уведомление о начале процесса
    bot.send_message(
        chat_id, 
        "⏳ **Начинаю удаление постов за период...**\n"
        f"📆 Период: {start_date} - {end_date}\n\n"
        "🔄 Процесс пошел, это может занять несколько минут...\n"
        "✅ Дождитесь отчета о результатах.",
        parse_mode='Markdown'

        )
    
    try:
        result = delete_posts_by_period(params, start_date, end_date, max_posts=1000, chat_id=chat_id)
        bot.send_message(message.chat.id, result, reply_markup=main_menu_keyboard())
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Ошибка: {str(e)}", reply_markup=main_menu_keyboard())
        
@bot.message_handler(commands=['edit','3','редактировать'])

def start_command(message):
    bot.reply_to(message, "Введите номер  поста для редактирования 5 цифр:")  
    bot.register_next_step_handler(message, get_input_text_for_edit)
    
def get_input_text_for_edit(message):
    edit_posts(message.text)
##    bot.reply_to(message,result)

@bot.message_handler(commands=['help','?','помощь','4'])
def start_command(message):
    bot.reply_to(message, '📋 **Доступные команды:**\n\n'
                 '🔹 **/start** - начать работу и выбрать режим\n'
                 '🔹 **/mode** - сменить режим (группа/личная стена)\n'
                 '🔹 **/post** или /1 - создать новый пост\n'
                 '🔹 **/delete** или /2 - удалить пост по номеру\n'
                 '🔹 **/delete_period** - удалить посты за период\n'
                 '🔹 **/edit** или /3 - редактировать пост\n'
                 '🔹 **/help** или /4 - эта справка\n\n'
                 '💡 **Текущий режим:** можно проверить через /mode',
                 parse_mode='Markdown')


@bot.callback_query_handler(func=lambda call: True)
def callback_mode(call):
    chat_id = call.message.chat.id
    
    if call.data == 'mode_group':
        user_choice[chat_id] = {
            'mode': 'group',
            'owner_id': id,  # берем из переменной id (уже с минусом)
            'token': token
        }
        bot.edit_message_text(
            "✅ Режим: **ГРУППА**\nТеперь все посты будут публиковаться в группу",
            chat_id,
            call.message.message_id,
            parse_mode='Markdown'
        )
        bot.send_message(
            chat_id,
            "📋 **Главное меню**\nВыберите действие:",
            reply_markup=main_menu_keyboard(),
            parse_mode='Markdown'
        )
        
    elif call.data == 'mode_personal':
        # Берем личный ID из переменных окружения
        personal_id = int(os.getenv('VK_USER_ID', '336407119'))
        user_choice[chat_id] = {
            'mode': 'personal',
            'owner_id': personal_id,
            'token': token
        }
        bot.edit_message_text(
            "✅ Режим: **ЛИЧНАЯ СТЕНА**\nТеперь все посты будут публиковаться на вашу стену",
            chat_id,
            call.message.message_id,
            parse_mode='Markdown'
        )
        bot.send_message(
            chat_id,
            "📋 **Главное меню**\nВыберите действие:",
            reply_markup=main_menu_keyboard(),
            parse_mode='Markdown'
        )
        
@bot.message_handler(func=lambda message: True)
def handle_buttons(message):
    chat_id = message.chat.id
    text = message.text
    
    print(f"🔍 НАЖАТА КНОПКА: '{text}'")  # ОТЛАДКА - смотрим что приходит
    
    # Проверяем все возможные варианты текста кнопки помощи
    if text in ["❓ Помощь", "Помощь", "help", "❓"]:
        print("✅ ОБНАРУЖЕНА КНОПКА ПОМОЩИ")
        # Отправляем справку без Markdown
        help_text = '📋 Доступные команды:\n\n'\
                    '🔹 /start - начать работу\n'\
                    '🔹 /mode - сменить режим\n'\
                    '🔹 /post - новый пост\n'\
                    '🔹 /delete - удалить пост\n'\
                    '🔹 /delete_period - удалить за период\n'\
                    '🔹 /status - текущий режим\n'\
                    '🔹 /help - помощь'
        
        bot.send_message(chat_id, help_text, reply_markup=main_menu_keyboard())
        return
    
    # Остальные кнопки
    if text == "❌ Отмена":
        bot.send_message(chat_id, "📋 Главное меню:", reply_markup=main_menu_keyboard())
    elif text == "📝 Новый пост":
        if chat_id not in user_choice:
            bot.send_message(chat_id, "❌ Сначала выберите режим через /start", reply_markup=main_menu_keyboard())
            return
        bot.send_message(chat_id, "Введите текст поста:", reply_markup=cancel_keyboard())
        bot.register_next_step_handler(message, get_input_text)
    elif text == "🗑 Удалить пост":
        if chat_id not in user_choice:
            bot.send_message(chat_id, "❌ Сначала выберите режим через /start", reply_markup=main_menu_keyboard())
            return
        bot.send_message(chat_id, "Введите номер поста для удаления (5 цифр):", reply_markup=cancel_keyboard())
        bot.register_next_step_handler(message, get_input_text_for_del)
    elif text == "📆 Удалить за период":
        if chat_id not in user_choice:
            bot.send_message(chat_id, "❌ Сначала выберите режим через /start", reply_markup=main_menu_keyboard())
            return
        bot.send_message(chat_id, "Введите начальную дату (ГГГГ-ММ-ДД):", reply_markup=cancel_keyboard())
        bot.register_next_step_handler(message, get_start_date)
    elif text == "ℹ Статус":
        if chat_id in user_choice:
            mode = user_choice[chat_id]['mode']
            status = "ГРУППА" if mode == 'group' else "ЛИЧНАЯ СТЕНА"
            bot.send_message(chat_id, f"✅ **Текущий режим:** {status}", reply_markup=main_menu_keyboard(), parse_mode='Markdown')
        else:
            bot.send_message(chat_id, "❌ Режим не выбран. Нажмите /start", reply_markup=main_menu_keyboard())
    elif text == "🔄 Сменить режим":
        keyboard = mode_keyboard()
        bot.send_message(chat_id, "Выберите режим работы:", reply_markup=keyboard)

#====================  ПУСК  ==============================================


# Создаем Flask приложение
app = Flask(__name__)

@app.route('/')
def index():
    return "Бот работает!"

@app.route('/webhook', methods=['POST'])
def webhook():
    """Принимаем обновления от Telegram"""
    update = request.get_json()
    if update:
        # Обрабатываем обновление в отдельном потоке
        threading.Thread(target=bot.process_new_updates, args=([update],)).start()
    return 'OK', 200

@app.route('/health')
def health():
    return 'OK', 200

def setup_webhook():
    """Устанавливаем вебхук"""
    webhook_url = f"https://{os.environ.get('RENDER_EXTERNAL_HOSTNAME')}/webhook"
    bot.remove_webhook()
    bot.set_webhook(url=webhook_url)
    print(f"✅ Вебхук установлен: {webhook_url}")

# Запуск через Flask (для Render)
if __name__ == '__main__':
    # Если запускаем на Render
    if os.environ.get('RENDER'):
        setup_webhook()
        port = int(os.environ.get('PORT', 5000))
        app.run(host='0.0.0.0', port=port)
    else:
        # Если запускаем локально - старый режим
        print("🟢 Запуск в локальном режиме (polling)")
        while True:
            try:
                bot.infinity_polling(timeout=60, long_polling_timeout=60)
            except Exception as e:
                print(f"🔴 Ошибка: {e}")
                print("🟡 Перезапуск через 5 секунд...")
                time.sleep(5)
                continue
            
# ========== КОНЕЦ БЛОКА ДЛЯ RENDER ==========    



