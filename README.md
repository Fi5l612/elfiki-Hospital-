# Elfiki-hospital (مستشفى الفكي)

Bilingual (English / Arabic) hospital appointment, inpatient visit, and staff portal built with **Flask** and **MySQL**.

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Database

```bash
mysql -u root -p < sql/schema_eer.sql
mysql -u root -p < sql/website_addon.sql
```

## Run

```bash
python app.py
```

Open `http://127.0.0.1:5000`.

## Demo Staff Login (`/employees`)

Default password for all accounts: `pass123`

- **CEO:** `506`
- **HR:** `412`
- **Pharmacist:** `318`
- **Doctors:** `721`, `722`, `731`, `732`, `741`, `742`, `751`, `752`, `761`, `762`
