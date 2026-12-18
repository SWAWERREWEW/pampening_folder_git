дневник 

py -3.12 -m venv .venv
.\.venv\Scripts\activate.bat
source .venv/bin/activate
pip install django
python manage.py migrate
python manage.py runserver
