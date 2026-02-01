# 🚀 Gateway de Telemetria MQTT - IoT Industrial

Sistema de monitoramento de máquinas industriais que comunica via MQTT e armazena dados em PostgreSQL.

## 📋 Requisitos

- Python 3.8+
- PostgreSQL 12+
- Acesso ao broker MQTT: `mqtt.taris.tec.br:1883`

## 🔧 Instalação

### 1. Clone/Baixe os arquivos do projeto

```bash
# Certifique-se de ter estes arquivos:
# - mqtt_gateway.py
# - generate_report.py
# - requirements.txt
# - .env.example
```

### 2. Instale as dependências

```bash
pip install -r requirements.txt
```

### 3. Configure o banco de dados PostgreSQL

Crie o banco de dados:

```sql
CREATE DATABASE iot_monitoring;
```

### 4. Configure as variáveis de ambiente

Copie o arquivo `.env.example` para `.env`:

```bash
cp .env.example .env
```

Edite o `.env` com suas credenciais:

```env
# Banco de Dados
DATABASE_USER=postgres
DATABASE_PASSWORD=sua_senha_aqui
DATABASE_HOST=localhost
DATABASE_PORT=5432
DATABASE_NAME=iot_monitoring

# MQTT
MQTT_BROKER=mqtt.taris.tec.br
MQTT_PORT=1883
MQTT_TOPIC=taris/sensor/msg

# Webhook para alertas (crie um em webhook.site)
WEBHOOK_URL=https://webhook.site/seu-id-aqui
```

## 🎯 Uso

### Iniciar o Gateway MQTT

```bash
python mqtt_gateway.py
```

O gateway irá:
- ✅ Conectar no PostgreSQL
- ✅ Criar/verificar tabelas
- ✅ Conectar no broker MQTT
- ✅ Escutar mensagens no tópico `taris/sensor/msg`
- ✅ Processar e salvar leituras
- ✅ Detectar variações anormais (>3 pontos da média)
- ✅ Enviar alertas para webhook

### Gerar Relatórios

**Últimas 10 leituras:**
```bash
python generate_report.py
```

**Últimas 20 leituras:**
```bash
python generate_report.py -n 20
```

**Filtrar por serial da máquina:**
```bash
python generate_report.py -s MAQUINA-001
```

**Exibir apenas alertas:**
```bash
python generate_report.py -a
```

**Combinar opções:**
```bash
python generate_report.py -n 15 -s MAQUINA-001 -a
```

## 📊 Formato da Mensagem MQTT

```json
{
  "serial": "MAQUINA-001",
  "msg": {
    "axis": [10.5, 20.3, 15.8],
    "input_volt": 220.5,
    "status_volt": 218.3,
    "status_battery": 95.2,
    "temperature": 45.6,
    "status": "OK"
  }
}
```

## 🚨 Sistema de Alertas

### 1. Alerta de Variação

Dispara quando qualquer eixo (X, Y ou Z) varia mais de **3 pontos** da média das últimas **10 leituras**.

**Exemplo:**
- Média do Eixo X nas últimas 10 leituras: 10.0
- Leitura atual do Eixo X: 15.0
- Variação: 5.0 pontos ✅ **ALERTA DISPARADO**

### 2. Alerta de Status ERRO

Dispara automaticamente quando o campo `status` da mensagem for `"ERRO"`.

Ambos os alertas são enviados para o webhook configurado em `WEBHOOK_URL`.

## 📁 Estrutura do Banco de Dados

### Tabela: `sensor_readings`

| Campo | Tipo | Descrição |
|-------|------|-----------|
| id | SERIAL | ID auto-incremento |
| serial | VARCHAR(100) | Identificador da máquina |
| axis_x | FLOAT | Valor do eixo X |
| axis_y | FLOAT | Valor do eixo Y |
| axis_z | FLOAT | Valor do eixo Z |
| input_volt | FLOAT | Voltagem de entrada |
| status_volt | FLOAT | Status da voltagem |
| status_battery | FLOAT | % da bateria |
| temperature | FLOAT | Temperatura |
| alert_flag | BOOLEAN | TRUE se houve alerta |
| alert_message | TEXT | Descrição do alerta |
| timestamp | TIMESTAMP | Data/hora da leitura |

## 🧪 Como Testar

### 1. Testar conexão MQTT

Use um cliente MQTT (MQTT Explorer, mqttx) e publique uma mensagem no tópico `taris/sensor/msg`:

```json
{
  "serial": "TESTE-001",
  "msg": {
    "axis": [10.0, 20.0, 15.0],
    "input_volt": 220.0,
    "status_volt": 218.0,
    "status_battery": 95.0,
    "temperature": 45.0
  }
}
```

### 2. Verificar se salvou no banco

```bash
python generate_report.py
```

### 3. Testar alerta de variação

Publique 10 mensagens com valores normais (ex: axis_x entre 10-12), depois publique uma com variação grande (ex: axis_x = 20).

### 4. Testar alerta de erro

Publique uma mensagem com `"status": "ERRO"`.

## 🛠️ Troubleshooting

### Erro: "Falha ao conectar no PostgreSQL"
- Verifique se o PostgreSQL está rodando
- Confirme as credenciais no `.env`
- Teste a conexão: `psql -h localhost -U postgres -d iot_monitoring`

### Erro: "Falha na conexão MQTT"
- Verifique se o broker está acessível
- Teste com: `ping mqtt.taris.tec.br`

### Não recebe mensagens MQTT
- Verifique se está publicando no tópico correto: `taris/sensor/msg`
- Confira se o cliente MQTT está conectado

## 📝 Logs

O gateway exibe logs em tempo real:

```
✓ Conectado ao PostgreSQL
✓ Tabela sensor_readings criada/verificada
✓ Conectado ao broker MQTT
✓ Subscrito no tópico: taris/sensor/msg
📩 Mensagem recebida
📊 Processando leitura - Serial: MAQUINA-001
✓ Leitura salva com ID: 123
✓ Leitura dentro da normalidade
```

## 🎓 Funcionalidades Implementadas

- ✅ Conexão MQTT com broker externo
- ✅ Processamento de JSON de sensores
- ✅ Persistência em PostgreSQL
- ✅ Análise de média das últimas 10 leituras
- ✅ Sistema de alertas por variação (>3 pontos)
- ✅ Alerta automático para status ERRO
- ✅ Integração com webhook externo
- ✅ Script CLI para geração de relatórios
- ✅ Filtros por serial e alertas
- ✅ Estatísticas gerais

## 📦 Estrutura de Arquivos

```
projeto/
├── mqtt_gateway.py      # Script principal do gateway
├── generate_report.py   # Gerador de relatórios
├── requirements.txt     # Dependências Python
├── .env.example         # Exemplo de configuração
├── .env                 # Configurações (não commitar!)
└── README.md           # Este arquivo
```

## 🤝 Desenvolvimento

Desenvolvido para monitoramento IoT de máquinas industriais.

**Stack:**
- Python 3
- PostgreSQL
- MQTT (paho-mqtt)
- Requests

---

**Dúvidas?** Verifique os logs do gateway ou do script de relatório! 🚀