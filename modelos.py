import sqlite3
import re
import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional

# ============ ENUMS ============
class TipoDocumento(Enum):
    DNI = "DNI"
    NIE = "NIE"
    PASAPORTE = "PASAPORTE"
    OTRO = "OTRO"

class TipoEntrada(Enum):
    GENERAL = "General"
    VIP = "VIP"
    INFANTIL = "Infantil"

# ============ VALIDADOR DE DOCUMENTOS ============
class ValidadorDocumento:
    """Valida DNI, NIE, pasaporte y documentos extranjeros."""
    
    @staticmethod
    def validar_dni(dni: str) -> bool:
        """Valida DNI español: 8 números + letra correcta."""
        dni = dni.upper().strip()
        if not re.match(r'^\d{8}[A-Z]$', dni):
            return False
        letras = "TRWAGMYFPDXBNJZSQVHLCKE"
        numero = int(dni[:8])
        letra = dni[8]
        return letras[numero % 23] == letra
    
    @staticmethod
    def validar_nie(nie: str) -> bool:
        """Valida NIE español: X/Y/Z + 7 números + letra."""
        nie = nie.upper().strip()
        if not re.match(r'^[XYZ]\d{7}[A-Z]$', nie):
            return False
        letras = "TRWAGMYFPDXBNJZSQVHLCKE"
        equivalencias = {'X': 0, 'Y': 1, 'Z': 2}
        numero = equivalencias[nie[0]] * 10000000 + int(nie[1:8])
        letra = nie[8]
        return letras[numero % 23] == letra
    
    @staticmethod
    def validar_pasaporte(pasaporte: str) -> bool:
        """Valida pasaporte: 6-9 caracteres alfanuméricos."""
        pasaporte = pasaporte.upper().strip()
        return bool(re.match(r'^[A-Z0-9]{6,9}$', pasaporte))
    
    @staticmethod
    def validar_documento_extranjero(documento: str, pais: str) -> bool:
        """Valida documento extranjero: 5-20 caracteres + país."""
        documento = documento.upper().strip()
        if not re.match(r'^[A-Z0-9]{5,20}$', documento):
            return False
        return bool(pais and pais.strip())
    
    @staticmethod
    def validar_documento_completo(tipo: str, numero: str, pais: str = '') -> bool:
        """Valida según el tipo de documento."""
        if tipo == 'DNI':
            return ValidadorDocumento.validar_dni(numero)
        elif tipo == 'NIE':
            return ValidadorDocumento.validar_nie(numero)
        elif tipo == 'PASAPORTE':
            return ValidadorDocumento.validar_pasaporte(numero)
        elif tipo == 'OTRO':
            return ValidadorDocumento.validar_documento_extranjero(numero, pais)
        return False
    
    @staticmethod
    def validar_email(email: str) -> bool:
        return bool(re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', email))

# ============ ALGORITMO DE LEVENSHTEIN (Damerau) ============
def distancia_levenshtein(s1: str, s2: str) -> int:
    """Calcula la distancia de Damerau-Levenshtein entre dos cadenas."""
    s1 = s1.lower().strip()
    s2 = s2.lower().strip()
    
    if s1 == s2:
        return 0
    if len(s1) == 0:
        return len(s2)
    if len(s2) == 0:
        return len(s1)
    
    # Matriz (len1+1) x (len2+1)
    matriz = [[0] * (len(s2) + 1) for _ in range(len(s1) + 1)]
    
    for i in range(len(s1) + 1):
        matriz[i][0] = i
    for j in range(len(s2) + 1):
        matriz[0][j] = j
    
    for i in range(1, len(s1) + 1):
        for j in range(1, len(s2) + 1):
            coste = 0 if s1[i-1] == s2[j-1] else 1
            
            matriz[i][j] = min(
                matriz[i-1][j] + 1,       # Borrar
                matriz[i][j-1] + 1,       # Insertar
                matriz[i-1][j-1] + coste  # Sustituir
            )
            
            # Transposición (Damerau)
            if i > 1 and j > 1 and s1[i-1] == s2[j-2] and s1[i-2] == s2[j-1]:
                matriz[i][j] = min(matriz[i][j], matriz[i-2][j-2] + coste)
    
    return matriz[len(s1)][len(s2)]

def similitud_porcentaje(s1: str, s2: str) -> float:
    """Devuelve el % de similitud entre 0 y 100."""
    distancia = distancia_levenshtein(s1, s2)
    longitud_max = max(len(s1), len(s2))
    if longitud_max == 0:
        return 100.0
    return round((1 - distancia / longitud_max) * 100, 2)

# ============ SIMILITUD DE JACCARD ============
def similitud_jaccard(texto1: str, texto2: str) -> float:
    """Calcula la similitud de Jaccard entre dos textos (por palabras)."""
    palabras1 = set(texto1.lower().strip().split())
    palabras2 = set(texto2.lower().strip().split())
    
    if not palabras1 or not palabras2:
        return 0.0
    
    interseccion = palabras1 & palabras2
    union = palabras1 | palabras2
    
    if not union:
        return 0.0
    
    return round(len(interseccion) / len(union) * 100, 2)

def es_nombre_duplicado(nombre: str, apellidos: str, nombres_existentes: list, umbral_jaccard: float = 60.0) -> Optional[dict]:
    """
    Comprueba si un nombre+apellidos es similar a los existentes usando Jaccard.
    Retorna dict con info si es duplicado, None si no.
    """
    nombre_completo = f"{nombre} {apellidos}".lower().strip()
    
    for existente in nombres_existentes:
        existente_completo = f"{existente['nombre']} {existente['apellidos']}".lower().strip()
        
        # Jaccard por palabras
        jaccard = similitud_jaccard(nombre_completo, existente_completo)
        
        # Levenshtein por caracteres
        levenshtein = similitud_porcentaje(nombre_completo, existente_completo)
        
        # Si cualquiera de las dos métricas supera el umbral
        if jaccard >= umbral_jaccard or levenshtein >= 85:
            return {
                "es_duplicado": True,
                "similar_a": f"{existente['nombre']} {existente['apellidos']}",
                "jaccard": jaccard,
                "levenshtein": levenshtein
            }
    
    return None

# ============ BASE DE DATOS SQLITE ============
class BaseDatos:
    """Gestiona la base de datos SQLite de SOINU."""
    
    def __init__(self, db_path: str = "soinu.db"):
        self.db_path = db_path
        self._inicializar()
    
    def _conectar(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    
    def _inicializar(self):
        """Crea las tablas si no existen."""
        conn = self._conectar()
        cursor = conn.cursor()
        
        # Tabla de usuarios (con UNIQUE en email y numero_documento)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                apellidos TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                tipo_documento TEXT NOT NULL,
                numero_documento TEXT NOT NULL UNIQUE,
                pais_emisor TEXT NOT NULL DEFAULT 'España',
                fecha_registro TEXT NOT NULL
            )
        """)
        
        # Tabla de asistentes
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS asistentes (
                id TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                apellidos TEXT NOT NULL,
                pais TEXT NOT NULL,
                tipo_documento TEXT NOT NULL,
                numero_documento TEXT NOT NULL,
                pais_emisor TEXT NOT NULL DEFAULT '',
                usuario_id TEXT,
                FOREIGN KEY (usuario_id) REFERENCES usuarios(id) ON DELETE SET NULL
            )
        """)
        
        # Tabla de festivales
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS festivales (
                id TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                fecha TEXT NOT NULL,
                lugar TEXT NOT NULL,
                aforo INTEGER NOT NULL,
                entradas_vendidas INTEGER NOT NULL DEFAULT 0
            )
        """)
        
        # Tabla de entradas
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS entradas (
                id TEXT PRIMARY KEY,
                tipo TEXT NOT NULL,
                precio REAL NOT NULL,
                usuario_comprador_id TEXT NOT NULL,
                asistente_id TEXT,
                festival_id TEXT NOT NULL,
                estado TEXT NOT NULL DEFAULT 'Vendida',
                fecha_compra TEXT NOT NULL,
                FOREIGN KEY (usuario_comprador_id) REFERENCES usuarios(id),
                FOREIGN KEY (asistente_id) REFERENCES asistentes(id),
                FOREIGN KEY (festival_id) REFERENCES festivales(id)
            )
        """)
        
        # Insertar festivales de ejemplo si no hay ninguno
        cursor.execute("SELECT COUNT(*) as count FROM festivales")
        if cursor.fetchone()['count'] == 0:
            festivales_ejemplo = [
                ("f1", "SOINU Festival 2026", "2026-07-15 18:00:00", "Bilbao Arena", 5000, 0),
                ("f2", "SOINU Rock Night", "2026-08-20 20:00:00", "Kursaal, Donostia", 3000, 0),
                ("f3", "SOINU Jazz Weekend", "2026-09-10 19:00:00", "Azkena, Gasteiz", 2000, 0),
            ]
            cursor.executemany(
                "INSERT INTO festivales (id, nombre, fecha, lugar, aforo, entradas_vendidas) VALUES (?, ?, ?, ?, ?, ?)",
                festivales_ejemplo
            )
        
        conn.commit()
        conn.close()
    
    # ============ USUARIOS ============
    def crear_usuario(self, usuario: dict) -> dict:
        conn = self._conectar()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """INSERT INTO usuarios 
                   (id, nombre, apellidos, email, password_hash, tipo_documento, numero_documento, pais_emisor, fecha_registro)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (usuario['id'], usuario['nombre'], usuario['apellidos'], usuario['email'],
                 usuario['password_hash'], usuario['tipo_documento'], usuario['numero_documento'],
                 usuario['pais_emisor'], usuario['fecha_registro'])
            )
            conn.commit()
            return usuario
        except sqlite3.IntegrityError as e:
            if 'UNIQUE constraint failed: usuarios.email' in str(e):
                raise ValueError("Ya existe un usuario con ese email")
            elif 'UNIQUE constraint failed: usuarios.numero_documento' in str(e):
                raise ValueError("Ya existe un usuario con ese número de documento")
            raise
        finally:
            conn.close()
    
    def obtener_usuario(self, usuario_id: str) -> Optional[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM usuarios WHERE id = ?", (usuario_id,))
        resultado = cursor.fetchone()
        conn.close()
        return dict(resultado) if resultado else None
    
    def obtener_usuario_por_email(self, email: str) -> Optional[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM usuarios WHERE email = ?", (email.lower(),))
        resultado = cursor.fetchone()
        conn.close()
        return dict(resultado) if resultado else None
    
    def obtener_usuario_por_documento(self, tipo: str, numero: str) -> Optional[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM usuarios WHERE tipo_documento = ? AND numero_documento = ?", 
                        (tipo, numero.upper()))
        resultado = cursor.fetchone()
        conn.close()
        return dict(resultado) if resultado else None
    
    def listar_usuarios(self, orden: str = "nombre", busqueda: str = "") -> List[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        
        columnas_validas = {"nombre", "apellidos", "email", "fecha_registro", "tipo_documento"}
        if orden not in columnas_validas:
            orden = "nombre"
        
        if busqueda:
            busqueda = f"%{busqueda}%"
            cursor.execute(
                f"""SELECT * FROM usuarios 
                    WHERE nombre LIKE ? OR apellidos LIKE ? OR email LIKE ? OR numero_documento LIKE ?
                    ORDER BY {orden}""",
                (busqueda, busqueda, busqueda, busqueda)
            )
        else:
            cursor.execute(f"SELECT * FROM usuarios ORDER BY {orden}")
        
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados
    
    def actualizar_usuario(self, usuario: dict) -> dict:
        conn = self._conectar()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """UPDATE usuarios 
                   SET nombre=?, apellidos=?, email=?, password_hash=?, 
                       tipo_documento=?, numero_documento=?, pais_emisor=?
                   WHERE id=?""",
                (usuario['nombre'], usuario['apellidos'], usuario['email'],
                 usuario['password_hash'], usuario['tipo_documento'],
                 usuario['numero_documento'], usuario['pais_emisor'], usuario['id'])
            )
            if cursor.rowcount == 0:
                raise ValueError("Usuario no encontrado")
            conn.commit()
            return usuario
        except sqlite3.IntegrityError as e:
            if 'UNIQUE constraint failed: usuarios.email' in str(e):
                raise ValueError("Ya existe otro usuario con ese email")
            elif 'UNIQUE constraint failed: usuarios.numero_documento' in str(e):
                raise ValueError("Ya existe otro usuario con ese número de documento")
            raise
        finally:
            conn.close()
    
    def eliminar_usuario(self, usuario_id: str) -> bool:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
        eliminado = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return eliminado
    
    # ============ ASISTENTES ============
    def crear_asistente(self, asistente: dict) -> dict:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO asistentes 
               (id, nombre, apellidos, pais, tipo_documento, numero_documento, pais_emisor, usuario_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (asistente['id'], asistente['nombre'], asistente['apellidos'], asistente['pais'],
             asistente['tipo_documento'], asistente['numero_documento'], asistente['pais_emisor'],
             asistente.get('usuario_id'))
        )
        conn.commit()
        conn.close()
        return asistente
    
    # ============ FESTIVALES ============
    def listar_festivales(self) -> List[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM festivales ORDER BY fecha")
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados
    
    def obtener_festival(self, festival_id: str) -> Optional[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM festivales WHERE id = ?", (festival_id,))
        resultado = cursor.fetchone()
        conn.close()
        return dict(resultado) if resultado else None
    
    def incrementar_entradas_vendidas(self, festival_id: str):
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("UPDATE festivales SET entradas_vendidas = entradas_vendidas + 1 WHERE id = ?", (festival_id,))
        conn.commit()
        conn.close()
    
    # ============ ENTRADAS ============
    def crear_entrada(self, entrada: dict) -> dict:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO entradas 
               (id, tipo, precio, usuario_comprador_id, asistente_id, festival_id, estado, fecha_compra)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (entrada['id'], entrada['tipo'], entrada['precio'],
             entrada['usuario_comprador_id'], entrada.get('asistente_id'),
             entrada['festival_id'], entrada['estado'], entrada['fecha_compra'])
        )
        conn.commit()
        conn.close()
        return entrada
    
    def listar_entradas(self) -> List[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT e.*, f.nombre as festival_nombre 
            FROM entradas e 
            LEFT JOIN festivales f ON e.festival_id = f.id
            ORDER BY e.fecha_compra DESC
        """)
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados

# ============ FUNCIONES AUXILIARES ============
def generar_id() -> str:
    return secrets.token_hex(4)

def hashear_password(password: str) -> str:
    salt = secrets.token_hex(16)
    hash = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}:{hash}"

def verificar_password(password: str, password_hash: str) -> bool:
    try:
        salt, hash_guardado = password_hash.split(":")
        hash_nuevo = hashlib.sha256((salt + password).encode()).hexdigest()
        return hash_nuevo == hash_guardado
    except:
        return False

# Instancia global de la base de datos
db = BaseDatos("soinu.db")