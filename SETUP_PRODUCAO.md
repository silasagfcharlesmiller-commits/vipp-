# Guia de Setup Inicial para Produção

## ⚠️ ANTES DE COMMITAR - Leia isto!

Seu projeto tinha dados sensíveis que foram adicionados ao `.gitignore`. Siga estes passos:

### 1. Se você JÁ fez commit com dados sensíveis (SSH, senhas, keys)
```bash
# Remova o histórico de git
cd seu-projeto
git rm --cached -r .
git add .
git commit -m "Remove sensitive files from history"
```

### 2. Configure suas variáveis locais (NUNCA versionadas)

Crie um arquivo `.env` **local** (este NÃO será enviado ao GitHub):
```bash
# Windows: no PowerShell
copy .env.example .env

# Linux/Mac:
cp .env.example .env
```

Edite o `.env` com suas credenciais reais.

### 3. Atualize seu settings.py para usar variáveis de ambiente

Adicione no início do `projeto_vipp/settings.py`:
```python
import os
from dotenv import load_dotenv

load_dotenv()  # Carrega variáveis do .env

# Depois altere:
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-vipp-hub-secret-key-automacao')
DEBUG = os.getenv('DEBUG', 'False') == 'True'
ALLOWED_HOSTS = os.getenv('ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
```

### 4. Primeiro commit no GitHub

```bash
# Vá para o diretório do projeto
cd c:\Users\acfov\Desktop\django

# Inicialize git (se ainda não fez)
git init

# Configure suas credenciais git
git config user.name "Seu Nome"
git config user.email "seu.email@gmail.com"

# Adicione todos os arquivos (exceto os do .gitignore)
git add .

# Primeiro commit
git commit -m "Initial commit: Django VIPP automation system"

# Adicione o repositório remoto
git remote add origin https://github.com/silasagfcharlesmiller-commits/seu-nome-repo.git

# Envie para o GitHub
git branch -M main
git push -u origin main
```

### 5. Commits futuros (mais simples)
```bash
git add .
git commit -m "Sua mensagem"
git push
```

## 🔑 Gerar nova SECRET_KEY (para produção)

No Python REPL:
```python
from django.core.management.utils import get_random_secret_key
print(get_random_secret_key())
```

Coloque o resultado no seu `.env`:
```
SECRET_KEY=sua-nova-chave-gerada-aleatoriamente
```

## ✅ Checklist antes de fazer push

- [ ] `.env` está no `.gitignore`
- [ ] `.env.local` existe mas NÃO vai ser versionado
- [ ] `config_ftp.json`, `config_sistema.json` e `config.json` estão no `.gitignore`
- [ ] `db.sqlite3` não será versionado
- [ ] `requirements.txt` atualizado com todas as dependências
- [ ] Testou `python manage.py check` - sem erros
- [ ] Testou rodar o servidor localmente: `python manage.py runserver`

## 🚨 Se você precisar remover arquivos que já foram commitados

```bash
# Remove do git mas mantém localmente
git rm --cached config_ftp.json config_sistema.json .env

# Commit a remoção
git commit -m "Remove sensitive files from version control"

# Push
git push
```

---

**Dúvidas?** Releia antes de fazer push!
