#!/usr/bin/env python3
"""
Gateway de Telemetria MQTT para Máquinas Industriais
Monitora sensores via MQTT e sincroniza com banco PostgreSQL
"""

import os
import json
from datetime import datetime
from statistics import mean
from dotenv import load_dotenv
import paho.mqtt.client as mqtt
import psycopg2
from psycopg2.extras import RealDictCursor
import requests

load_dotenv()

class DatabaseManager:
    def __init__(self):
        self.connection = None
        self.cursor = None
        self.config = {
            'host': os.getenv('DATABASE_HOST', 'localhost'),
            'database': os.getenv('DATABASE_NAME', 'iot_monitoring'),
            'user': os.getenv('DATABASE_USER', 'postgres'),
            'password': os.getenv('DATABASE_PASSWORD', ''),
            'port': os.getenv('DATABASE_PORT', '5432')
        }
    
    def connect(self):
        try:
            self.connection = psycopg2.connect(**self.config)
            self.cursor = self.connection.cursor()
            
            self.cursor.execute("SELECT version();")
            version = self.cursor.fetchone()
            print(f"✓ Conectado ao PostgreSQL: {version[0][:50]}...")
            return True
            
        except Exception as e:
            print(f"✗ Erro ao conectar no PostgreSQL: {e}")
            return False
    
    def create_tables(self):
        try:
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS sensor_readings (
                    id SERIAL PRIMARY KEY,
                    serial VARCHAR(100) NOT NULL,
                    axis_x FLOAT NOT NULL,
                    axis_y FLOAT NOT NULL,
                    axis_z FLOAT NOT NULL,
                    input_volt FLOAT,
                    status_volt FLOAT,
                    status_battery FLOAT,
                    temperature FLOAT,
                    alert_flag BOOLEAN DEFAULT FALSE,
                    alert_message TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)
            
            self.cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_serial_timestamp 
                ON sensor_readings(serial, timestamp DESC);
            """)
            
            self.cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_alert_flag 
                ON sensor_readings(alert_flag) 
                WHERE alert_flag = TRUE;
            """)
            
            self.connection.commit()
            print("✓ Tabela sensor_readings criada/verificada com sucesso!")
            
        except Exception as e:
            print(f"✗ Erro ao criar tabela: {e}")
            self.connection.rollback()
    
    def disconnect(self):
        if self.cursor:
            self.cursor.close()
        if self.connection:
            self.connection.close()
            print("✓ Conexão PostgreSQL fechada")


class MqttHandler:
    def __init__(self, broker, port, topic, db_manager):
        self.broker = broker
        self.port = port
        self.topic = topic
        self.db = db_manager
        self.client = None
        self.webhook_url = os.getenv('WEBHOOK_URL', '')
        self.variance_threshold = 3  
        self.readings_to_analyze = 10  
    
    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"✓ Conectado ao broker MQTT: {self.broker}:{self.port}")
            client.subscribe(self.topic)
            print(f"✓ Subscrito no tópico: {self.topic}")
        else:
            print(f"✗ Falha na conexão MQTT. Código: {rc}")
    
    def on_disconnect(self, client, userdata, rc):
        if rc != 0:
            print(f"⚠️  Desconectado inesperadamente. Código: {rc}")
    
    def on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode('utf-8')
            print(f"📩 Mensagem recebida no tópico {msg.topic}")
            
            data = json.loads(payload)
            print(f"Payload: {json.dumps(data, indent=2)}")
            
            self.process_reading(data)
            
        except json.JSONDecodeError as e:
            print(f"✗ Erro ao parsear JSON: {e}")
        except Exception as e:
            print(f"✗ Erro ao processar mensagem: {e}", exc_info=True)
    
    def process_reading(self, data):
        try:
            serial = data.get('serial')
            msg = data.get('msg', {})
            
            if not serial or not msg:
                print("✗ Mensagem inválida: faltam campos 'serial' ou 'msg'")
                return
            
            axis = msg.get('axis', [0, 0, 0])
            if len(axis) < 3:
                print("✗ Array 'axis' deve conter 3 elementos")
                return
            
            axis_x, axis_y, axis_z = float(axis[0]), float(axis[1]), float(axis[2])
            
            input_volt = msg.get('input_volt')
            status_volt = msg.get('status_volt')
            status_battery = msg.get('status_battery')
            temperature = msg.get('temperature')
            status = msg.get('status', '').upper()
            
            print(f"📊 Processando leitura - Serial: {serial}, Eixos: [{axis_x}, {axis_y}, {axis_z}]")
            
            reading_id = self.save_reading(
                serial, axis_x, axis_y, axis_z,
                input_volt, status_volt, status_battery, temperature
            )
            
            if not reading_id:
                print("✗ Falha ao salvar leitura no banco")
                return
            
            self.check_variance_alert(serial, axis_x, axis_y, axis_z, reading_id)
            
            if status == "ERRO":
                print(f"⚠️  Status ERRO detectado para {serial}")
                self.send_error_alert(serial, data)
            
        except Exception as e:
            print(f"✗ Erro ao processar leitura: {e}", exc_info=True)
    
    def save_reading(self, serial, axis_x, axis_y, axis_z, 
                     input_volt, status_volt, status_battery, temperature):
        try:
            self.db.cursor.execute("""
                INSERT INTO sensor_readings 
                (serial, axis_x, axis_y, axis_z, input_volt, 
                 status_volt, status_battery, temperature)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
            """, (serial, axis_x, axis_y, axis_z, input_volt, 
                  status_volt, status_battery, temperature))
            
            reading_id = self.db.cursor.fetchone()[0]
            self.db.connection.commit()
            print(f"✓ Leitura salva com ID: {reading_id}")
            return reading_id
            
        except Exception as e:
            print(f"✗ Erro ao salvar leitura: {e}")
            self.db.connection.rollback()
            return None
    
    def check_variance_alert(self, serial, current_x, current_y, current_z, reading_id):
        try:
            self.db.cursor.execute("""
                SELECT axis_x, axis_y, axis_z 
                FROM sensor_readings 
                WHERE serial = %s AND id != %s
                ORDER BY timestamp DESC 
                LIMIT %s
            """, (serial, reading_id, self.readings_to_analyze))
            
            rows = self.db.cursor.fetchall()
            
            if len(rows) < self.readings_to_analyze:
                print(f"ℹ️  Apenas {len(rows)} leituras disponíveis. Necessário {self.readings_to_analyze} para análise.")
                return
            
            avg_x = mean([row[0] for row in rows])
            avg_y = mean([row[1] for row in rows])
            avg_z = mean([row[2] for row in rows])
            
            print(f"Médias - X: {avg_x:.2f}, Y: {avg_y:.2f}, Z: {avg_z:.2f}")
            
            var_x = abs(current_x - avg_x)
            var_y = abs(current_y - avg_y)
            var_z = abs(current_z - avg_z)
            
            print(f"Variações - X: {var_x:.2f}, Y: {var_y:.2f}, Z: {var_z:.2f}")
            
            alerts = []
            if var_x > self.variance_threshold:
                alerts.append(f"Eixo X variou {var_x:.2f} pontos (média: {avg_x:.2f}, atual: {current_x:.2f})")
            if var_y > self.variance_threshold:
                alerts.append(f"Eixo Y variou {var_y:.2f} pontos (média: {avg_y:.2f}, atual: {current_y:.2f})")
            if var_z > self.variance_threshold:
                alerts.append(f"Eixo Z variou {var_z:.2f} pontos (média: {avg_z:.2f}, atual: {current_z:.2f})")
            
            if alerts:
                alert_message = "; ".join(alerts)
                print(f"🚨 ALERTA - {serial}: {alert_message}")
                
                self.db.cursor.execute("""
                    UPDATE sensor_readings 
                    SET alert_flag = TRUE, alert_message = %s
                    WHERE id = %s
                """, (alert_message, reading_id))
                self.db.connection.commit()
                
                self.send_variance_alert(serial, alert_message)
            else:
                print(f"✓ Leitura dentro da normalidade para {serial}")
                
        except Exception as e:
            print(f"✗ Erro ao verificar variação: {e}", exc_info=True)
    
    def send_variance_alert(self, serial, message):
        """Envia alerta de variação para webhook"""
        if not self.webhook_url:
            print("⚠️  WEBHOOK_URL não configurada. Alerta não enviado.")
            return
        
        try:
            payload = {
                "type": "VARIANCE_ALERT",
                "serial": serial,
                "message": message,
                "timestamp": datetime.now().isoformat()
            }
            
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=5
            )
            
            if response.status_code == 200:
                print(f"✓ Alerta de variação enviado para webhook: {serial}")
            else:
                print(f"⚠️  Webhook respondeu com status {response.status_code}")
                
        except requests.exceptions.RequestException as e:
            print(f"✗ Erro ao enviar alerta para webhook: {e}")
    
    def send_error_alert(self, serial, data):
        """Envia alerta de status ERRO para webhook"""
        if not self.webhook_url:
            print("⚠️  WEBHOOK_URL não configurada. Alerta de erro não enviado.")
            return
        
        try:
            payload = {
                "type": "ERROR_STATUS",
                "serial": serial,
                "message": f"Máquina {serial} reportou status ERRO",
                "data": data,
                "timestamp": datetime.now().isoformat()
            }
            
            response = requests.post(
                self.webhook_url,
                json=payload,
                timeout=5
            )
            
            if response.status_code == 200:
                print(f"✓ Alerta de ERRO enviado para webhook: {serial}")
            else:
                print(f"⚠️  Webhook respondeu com status {response.status_code}")
                
        except requests.exceptions.RequestException as e:
            print(f"✗ Erro ao enviar alerta de erro para webhook: {e}")
    
    def connect(self):
        try:
            self.client = mqtt.Client()
            
            self.client.on_connect = self.on_connect
            self.client.on_message = self.on_message
            self.client.on_disconnect = self.on_disconnect
            
            print(f"Conectando em {self.broker}:{self.port}...")
            self.client.connect(self.broker, self.port, keepalive=60)
            
            print("🎧 Gateway MQTT iniciado. Aguardando mensagens...")
            self.client.loop_forever()
            
        except KeyboardInterrupt:
            print("\n👋 Encerrando gateway...")
            if self.client:
                self.client.disconnect()
        except Exception as e:
            print(f"✗ Erro ao conectar MQTT: {e}", exc_info=True)


def main():
    print("=" * 60)
    print("🚀 Gateway de Telemetria MQTT - Iniciando...")
    print("=" * 60)
    
    db = DatabaseManager()
    if not db.connect():
        print("✗ Falha ao conectar no banco. Encerrando.")
        return
    
    db.create_tables()
    
    mqtt_broker = os.getenv('MQTT_BROKER', 'mqtt.taris.tec.br')
    mqtt_port = int(os.getenv('MQTT_PORT', '1883'))
    mqtt_topic = os.getenv('MQTT_TOPIC', 'taris/sensor/msg')
    
    mqtt_handler = MqttHandler(
        broker=mqtt_broker,
        port=mqtt_port,
        topic=mqtt_topic,
        db_manager=db
    )
    
    try:
        mqtt_handler.connect()
    except KeyboardInterrupt:
        print("\n👋 Encerrando aplicação...")
        db.disconnect()
    
    print("✓ Aplicação encerrada.")


if __name__ == "__main__":
    main()