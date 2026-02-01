import os
import sys
import argparse
from datetime import datetime
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor

load_dotenv()


class ReportGenerator:
    def __init__(self):
        self.connection = None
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
            return True
        except Exception as e:
            print(f"✗ Erro ao conectar no PostgreSQL: {e}")
            return False
    
    def disconnect(self):
        if self.connection:
            self.connection.close()
    
    def get_latest_readings(self, limit=10, serial=None):
        try:
            cursor = self.connection.cursor(cursor_factory=RealDictCursor)
            
            if serial:
                query = """
                    SELECT * FROM sensor_readings
                    WHERE serial = %s
                    ORDER BY timestamp DESC
                    LIMIT %s
                """
                cursor.execute(query, (serial, limit))
            else:
                query = """
                    SELECT * FROM sensor_readings
                    ORDER BY timestamp DESC
                    LIMIT %s
                """
                cursor.execute(query, (limit,))
            
            rows = cursor.fetchall()
            cursor.close()
            return rows
            
        except Exception as e:
            print(f"✗ Erro ao buscar leituras: {e}")
            return []
    
    def get_alerts(self, limit=10):
        try:
            cursor = self.connection.cursor(cursor_factory=RealDictCursor)
            
            query = """
                SELECT * FROM sensor_readings
                WHERE alert_flag = TRUE
                ORDER BY timestamp DESC
                LIMIT %s
            """
            cursor.execute(query, (limit,))
            
            rows = cursor.fetchall()
            cursor.close()
            return rows
            
        except Exception as e:
            print(f"✗ Erro ao buscar alertas: {e}")
            return []
    
    def get_statistics(self, serial=None):
        try:
            cursor = self.connection.cursor()
            
            if serial:
                query = """
                    SELECT 
                        COUNT(*) as total,
                        COUNT(CASE WHEN alert_flag = TRUE THEN 1 END) as alertas,
                        AVG(axis_x) as avg_x,
                        AVG(axis_y) as avg_y,
                        AVG(axis_z) as avg_z,
                        AVG(temperature) as avg_temp
                    FROM sensor_readings
                    WHERE serial = %s
                """
                cursor.execute(query, (serial,))
            else:
                query = """
                    SELECT 
                        COUNT(*) as total,
                        COUNT(CASE WHEN alert_flag = TRUE THEN 1 END) as alertas,
                        COUNT(DISTINCT serial) as maquinas,
                        AVG(axis_x) as avg_x,
                        AVG(axis_y) as avg_y,
                        AVG(axis_z) as avg_z,
                        AVG(temperature) as avg_temp
                    FROM sensor_readings
                """
                cursor.execute(query)
            
            row = cursor.fetchone()
            cursor.close()
            return row
            
        except Exception as e:
            print(f"✗ Erro ao calcular estatísticas: {e}")
            return None
    
    def print_reading(self, reading):
        alert_icon = "🚨" if reading['alert_flag'] else "✓"
        timestamp = reading['timestamp'].strftime("%Y-%m-%d %H:%M:%S")
        
        print(f"{alert_icon} ID: {reading['id']} | Serial: {reading['serial']}")
        print(f"   Timestamp: {timestamp}")
        print(f"   Eixos: X={reading['axis_x']:.2f}, Y={reading['axis_y']:.2f}, Z={reading['axis_z']:.2f}")
        
        if reading['temperature']:
            print(f"   Temperatura: {reading['temperature']:.2f}°C")
        
        if reading['input_volt']:
            print(f"   Voltagem: {reading['input_volt']:.2f}V")
        
        if reading['status_battery']:
            print(f"   Bateria: {reading['status_battery']:.1f}%")
        
        if reading['alert_flag'] and reading['alert_message']:
            print(f"   ⚠️  ALERTA: {reading['alert_message']}")
        
        print()
    
    def generate_report(self, limit=10, serial=None, alerts_only=False):
        """Gera o relatório completo"""
        print("=" * 80)
        print("📊 RELATÓRIO DE LEITURAS DE SENSORES")
        print("=" * 80)
        print()
        
        stats = self.get_statistics(serial)
        if stats:
            print("📈 ESTATÍSTICAS GERAIS:")
            print("-" * 80)
            print(f"Total de leituras: {stats[0]}")
            print(f"Leituras com alerta: {stats[1]}")
            
            if not serial and len(stats) > 2:
                print(f"Máquinas monitoradas: {stats[2]}")
            
            if stats[-4]:  # avg_x
                print(f"Média Eixo X: {stats[-4]:.2f}")
                print(f"Média Eixo Y: {stats[-3]:.2f}")
                print(f"Média Eixo Z: {stats[-2]:.2f}")
            
            if stats[-1]:  # avg_temp
                print(f"Temperatura média: {stats[-1]:.2f}°C")
            
            print()
        
        if alerts_only:
            print(f"🚨 ÚLTIMOS {limit} ALERTAS:")
            readings = self.get_alerts(limit)
        else:
            if serial:
                print(f"📋 ÚLTIMAS {limit} LEITURAS - Serial: {serial}")
            else:
                print(f"📋 ÚLTIMAS {limit} LEITURAS:")
        
        print("-" * 80)
        
        if not alerts_only:
            readings = self.get_latest_readings(limit, serial)
        
        if not readings:
            print("Nenhuma leitura encontrada.")
        else:
            for reading in readings:
                self.print_reading(reading)
        
        print("=" * 80)


def main():
    parser = argparse.ArgumentParser(
        description='Gera relatório das leituras de sensores'
    )
    parser.add_argument(
        '-n', '--limit',
        type=int,
        default=10,
        help='Número de leituras a exibir (padrão: 10)'
    )
    parser.add_argument(
        '-s', '--serial',
        type=str,
        help='Filtrar por serial da máquina'
    )
    parser.add_argument(
        '-a', '--alerts',
        action='store_true',
        help='Exibir apenas leituras com alertas'
    )
    
    args = parser.parse_args()
    
    generator = ReportGenerator()
    if not generator.connect():
        print("✗ Falha ao conectar no banco de dados.")
        sys.exit(1)
    
    try:
        generator.generate_report(
            limit=args.limit,
            serial=args.serial,
            alerts_only=args.alerts
        )
    finally:
        generator.disconnect()


if __name__ == "__main__":
    main()