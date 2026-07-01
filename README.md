# VIPP - Sistema de Automação de Expedição

Sistema Django para automação e controle de expedição com integração FTP e scraping web.

## 📋 Requisitos

- Python 3.10+
- Django 4.2+
- pip

## 🚀 Instalação

### 1. Clone o repositório
```bash
git clone https://github.com/silasagfcharlesmiller-commits/seu-repo-name.git
cd seu-repo-name
```

### 2. Crie um ambiente virtual
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/Mac
python -m venv venv
source venv/bin/activate
```

### 3. Instale as dependências
```bash
pip install -r requirements.txt
```

### 4. Configure as variáveis de ambiente
```bash
# Copie o arquivo de exemplo
copy .env.example .env

# Edite o .env com suas credenciais reais
```

### 5. Crie o banco de dados
```bash
python manage.py migrate
python gerenciar.py
```

### 6. Inicie o servidor
```bash
python manage.py runserver 0.0.0.0:8000
```

## 📁 Estrutura do Projeto

```
├── projeto_vipp/       # Configurações principais do Django
│   ├── settings.py     # Configurações do Django
│   ├── urls.py         # Rotas principais
│   └── wsgi.py         # Aplicação WSGI
├── expedicao/          # App principal
│   ├── views.py        # Views
│   ├── urls.py         # Rotas da app
│   ├── tasks.py        # Tarefas Celery
│   └── templates/      # Templates HTML
├── nf/                 # App de NFe
├── .env.example        # Variáveis de ambiente (exemplo)
└── requirements.txt    # Dependências do projeto
```

## 🔒 Segurança

⚠️ **IMPORTANTE**: 
- Nunca commite o arquivo `.env` com suas credenciais reais
- Sempre use `.env.example` como template
- Altere a `SECRET_KEY` em produção
- Defina `DEBUG=False` em produção

## 📝 Variáveis de Ambiente

Ver `.env.example` para todas as variáveis necessárias.

## 🛠️ Desenvolvimento

Antes de fazer commit, certifique-se de:
- Executar `python manage.py check`
- Limpar `__pycache__` e `.pyc`
- Não commitar arquivos sensíveis

## 📞 Suporte

Para dúvidas ou problemas, entre em contato.

## 📄 Licença

Proprietary - Todos os direitos reservados.
