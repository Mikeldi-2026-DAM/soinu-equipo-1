import sqlite3
import re
import hashlib
import secrets
import unicodedata
from datetime import datetime
from enum import Enum
from typing import List, Optional, Dict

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
        if tipo == 'NIE':
            return ValidadorDocumento.validar_nie(numero)
        if tipo == 'PASAPORTE':
            return ValidadorDocumento.validar_pasaporte(numero)
        if tipo == 'OTRO':
            return ValidadorDocumento.validar_documento_extranjero(numero, pais)
        return False
    
    @staticmethod
    def validar_email(email: str) -> bool:
        return bool(re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', email))

# ============ UTILIDADES DE NORMALIZACIÓN ============
def normalizar_texto(texto: str) -> str:
    """Convierte a minúsculas, quita tildes, puntuación y espacios extra."""
    texto = texto.lower().strip()
    # Quitar tildes
    texto = ''.join(
        c for c in unicodedata.normalize('NFD', texto)
        if unicodedata.category(c) != 'Mn'
    )
    # Quitar puntuación
    texto = re.sub(r'[^\w\s]', '', texto)
    # Colapsar espacios
    texto = re.sub(r'\s+', ' ', texto)
    return texto

# ============ ALGORITMO DE LEVENSHTEIN (Damerau) ============
def distancia_levenshtein(s1: str, s2: str) -> int:
    """Calcula la distancia de Damerau-Levenshtein entre dos cadenas."""
    s1 = normalizar_texto(s1)
    s2 = normalizar_texto(s2)
    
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
            
            # Transposición (Damerau) - CORREGIDO: siempre cuesta 1
            if i > 1 and j > 1 and s1[i-1] == s2[j-2] and s1[i-2] == s2[j-1]:
                matriz[i][j] = min(matriz[i][j], matriz[i-2][j-2] + 1)
    
    return matriz[len(s1)][len(s2)]

def similitud_porcentaje(s1: str, s2: str) -> float:
    """Devuelve el % de similitud entre 0 y 100."""
    s1_norm = normalizar_texto(s1)
    s2_norm = normalizar_texto(s2)
    distancia = distancia_levenshtein(s1_norm, s2_norm)
    longitud_max = max(len(s1_norm), len(s2_norm))
    if longitud_max == 0:
        return 100.0
    return round((1 - distancia / longitud_max) * 100, 2)

# ============ SIMILITUD DE JACCARD ============
def similitud_jaccard(texto1: str, texto2: str) -> float:
    """Calcula la similitud de Jaccard entre dos textos (por palabras).
    Devuelve un valor entre 0 y 100.
    Nota: si ambos textos están vacíos, devuelve 0 (no 1) por conveniencia
    en el contexto de detección de duplicados."""
    palabras1 = set(normalizar_texto(texto1).split())
    palabras2 = set(normalizar_texto(texto2).split())
    
    if not palabras1 or not palabras2:
        return 0.0
    
    interseccion = palabras1 & palabras2
    union = palabras1 | palabras2
    
    return round(len(interseccion) / len(union) * 100, 2)

def es_nombre_duplicado(
    nombre: str,
    apellidos: str,
    nombres_existentes: List[Dict],
    umbral_jaccard: float = 60.0,
    umbral_levenshtein: float = 85.0
) -> Optional[dict]:
    """
    Comprueba si un nombre+apellidos es similar a los existentes usando Jaccard y Levenshtein.
    Retorna dict con info si es duplicado, None si no.
    """
    nombre_completo = f"{nombre} {apellidos}"
    
    for existente in nombres_existentes:
        existente_completo = f"{existente['nombre']} {existente['apellidos']}"
        
        jaccard = similitud_jaccard(nombre_completo, existente_completo)
        levenshtein = similitud_porcentaje(nombre_completo, existente_completo)
        
        if jaccard >= umbral_jaccard or levenshtein >= umbral_levenshtein:
            return {
                "es_duplicado": True,
                "similar_a": existente_completo,
                "jaccard": jaccard,
                "levenshtein": levenshtein
            }
    
    return None

# ============ BASE DE DATOS SQLITE ============
class BaseDatos:
    """Gestiona la base de datos SQLite de SOINU."""
    
    # Mapeo seguro de columnas para ORDER BY
    COLUMNAS_ORDEN_USUARIOS = {
        "nombre", "apellidos", "email", "fecha_registro", "tipo_documento"
    }
    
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
        # Validación básica de claves requeridas
        claves_requeridas = ['id', 'nombre', 'apellidos', 'email', 'password_hash',
                             'tipo_documento', 'numero_documento', 'fecha_registro']
        for clave in claves_requeridas:
            if clave not in usuario:
                raise ValueError(f"Falta el campo obligatorio: {clave}")
        
        conn = self._conectar()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """INSERT INTO usuarios 
                   (id, nombre, apellidos, email, password_hash, tipo_documento, 
                    numero_documento, pais_emisor, fecha_registro)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (usuario['id'], usuario['nombre'], usuario['apellidos'],
                 usuario['email'].lower(), usuario['password_hash'],
                 usuario['tipo_documento'], usuario['numero_documento'].upper(),
                 usuario.get('pais_emisor', 'España'), usuario['fecha_registro'])
            )
            conn.commit()
            return usuario
        except sqlite3.IntegrityError as e:
            error_str = str(e)
            if 'usuarios.email' in error_str:
                raise ValueError("Ya existe un usuario con ese email")
            if 'usuarios.numero_documento' in error_str:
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
        cursor.execute(
            "SELECT * FROM usuarios WHERE tipo_documento = ? AND numero_documento = ?",
            (tipo, numero.upper())
        )
        resultado = cursor.fetchone()
        conn.close()
        return dict(resultado) if resultado else None
    
    def listar_usuarios(self, orden: str = "nombre", busqueda: str = "") -> List[dict]:
        # Validación segura de la columna de orden
        if orden not in self.COLUMNAS_ORDEN_USUARIOS:
            orden = "nombre"
        
        conn = self._conectar()
        cursor = conn.cursor()
        
        if busqueda:
            patron = f"%{busqueda}%"
            # CORREGIDO: orden se pasa como literal validado, no como parámetro
            query = f"""
                SELECT * FROM usuarios 
                WHERE nombre LIKE ? OR apellidos LIKE ? OR email LIKE ? OR numero_documento LIKE ?
                ORDER BY {orden}
            """
            cursor.execute(query, (patron, patron, patron, patron))
        else:
            query = f"SELECT * FROM usuarios ORDER BY {orden}"
            cursor.execute(query)
        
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
                (usuario['nombre'], usuario['apellidos'],
                 usuario['email'].lower(), usuario['password_hash'],
                 usuario['tipo_documento'], usuario['numero_documento'].upper(),
                 usuario['pais_emisor'], usuario['id'])
            )
            if cursor.rowcount == 0:
                raise ValueError("Usuario no encontrado")
            conn.commit()
            return usuario
        except sqlite3.IntegrityError as e:
            error_str = str(e)
            if 'usuarios.email' in error_str:
                raise ValueError("Ya existe otro usuario con ese email")
            if 'usuarios.numero_documento' in error_str:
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
        claves_requeridas = ['id', 'nombre', 'apellidos', 'pais',
                             'tipo_documento', 'numero_documento']
        for clave in claves_requeridas:
            if clave not in asistente:
                raise ValueError(f"Falta el campo obligatorio: {clave}")
        
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute(
            """INSERT INTO asistentes 
               (id, nombre, apellidos, pais, tipo_documento, numero_documento, 
                pais_emisor, usuario_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (asistente['id'], asistente['nombre'], asistente['apellidos'],
             asistente['pais'], asistente['tipo_documento'],
             asistente['numero_documento'].upper(),
             asistente.get('pais_emisor', ''), asistente.get('usuario_id'))
        )
        conn.commit()
        conn.close()
        return asistente
    
    def listar_asistentes_por_usuario(self, usuario_id: str) -> List[dict]:
        """Devuelve los asistentes asociados a un usuario."""
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT * FROM asistentes WHERE usuario_id = ? ORDER BY apellidos, nombre",
            (usuario_id,)
        )
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados
    
    def obtener_asistente(self, asistente_id: str) -> Optional[dict]:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM asistentes WHERE id = ?", (asistente_id,))
        resultado = cursor.fetchone()
        conn.close()
        return dict(resultado) if resultado else None
    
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
    
    def incrementar_entradas_vendidas(self, festival_id: str) -> bool:
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE festivales SET entradas_vendidas = entradas_vendidas + 1 WHERE id = ?",
            (festival_id,)
        )
        actualizado = cursor.rowcount > 0
        conn.commit()
        conn.close()
        return actualizado
    
    # ============ ENTRADAS ============
    def crear_entrada(self, entrada: dict) -> dict:
        claves_requeridas = ['id', 'tipo', 'precio', 'usuario_comprador_id',
                             'festival_id', 'fecha_compra']
        for clave in claves_requeridas:
            if clave not in entrada:
                raise ValueError(f"Falta el campo obligatorio: {clave}")
        
        conn = self._conectar()
        cursor = conn.cursor()
        try:
            cursor.execute(
                """INSERT INTO entradas 
                   (id, tipo, precio, usuario_comprador_id, asistente_id, 
                    festival_id, estado, fecha_compra)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (entrada['id'], entrada['tipo'], entrada['precio'],
                 entrada['usuario_comprador_id'], entrada.get('asistente_id'),
                 entrada['festival_id'], entrada.get('estado', 'Vendida'),
                 entrada['fecha_compra'])
            )
            # Incrementar contador del festival
            cursor.execute(
                "UPDATE festivales SET entradas_vendidas = entradas_vendidas + 1 WHERE id = ?",
                (entrada['festival_id'],)
            )
            conn.commit()
            return entrada
        finally:
            conn.close()
    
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
    
    def listar_entradas_por_usuario(self, usuario_id: str) -> List[dict]:
        """Devuelve las entradas compradas por un usuario."""
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT e.*, f.nombre as festival_nombre 
            FROM entradas e 
            LEFT JOIN festivales f ON e.festival_id = f.id
            WHERE e.usuario_comprador_id = ?
            ORDER BY e.fecha_compra DESC
        """, (usuario_id,))
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados
    
    def listar_entradas_por_festival(self, festival_id: str) -> List[dict]:
        """Devuelve las entradas de un festival concreto."""
        conn = self._conectar()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT e.*, u.nombre as comprador_nombre, u.apellidos as comprador_apellidos
            FROM entradas e 
            LEFT JOIN usuarios u ON e.usuario_comprador_id = u.id
            WHERE e.festival_id = ?
            ORDER BY e.fecha_compra DESC
        """, (festival_id,))
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados

# ============ FUNCIONES AUXILIARES ============
def generar_id() -> str:
    return secrets.token_hex(4)

def hashear_password(password: str) -> str:
    """Genera un hash seguro con salt usando SHA-256."""
    salt = secrets.token_hex(16)
    # CORREGIDO: la variable ya no se llama 'hash' (palabra reservada)
    hash_hex = hashlib.sha256((salt + password).encode()).hexdigest()
    return f"{salt}:{hash_hex}"

def verificar_password(password: str, password_hash: str) -> bool:
    """Verifica una contraseña contra su hash almacenado."""
    try:
        salt, hash_guardado = password_hash.split(":")
        hash_nuevo = hashlib.sha256((salt + password).encode()).hexdigest()
        # Comparación segura contra ataques de timing
        return secrets.compare_digest(hash_nuevo, hash_guardado)
    except (ValueError, AttributeError):
        # CORREGIDO: except específico, no captura todo
        return False

# ============ INSTANCIA GLOBAL ============
db = BaseDatos("soinu.db")