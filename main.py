# ============ IMPORTS ============
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from datetime import datetime
import secrets

from modelos import (
    BaseDatos,
    ValidadorDocumento,
    TipoDocumento,
    TipoEntrada,
    generar_id,
    hashear_password,
    verificar_password,
    es_nombre_duplicado,
)

# ============ INICIALIZACIÓN ============
app = FastAPI(title="SOINU Festival")

# Middleware de sesión (OBLIGATORIO para usar session en templates)
app.add_middleware(SessionMiddleware, secret_key="clave-secreta-sobin-2026-cambia-en-produccion")

templates = Jinja2Templates(directory="templates")
db = BaseDatos("soinu.db")

# ============ FUNCIÓN AUXILIAR ============
def ctx(request: Request, **kwargs):
    """Crea el contexto con session para los templates."""
    contexto = {
        "request": request,
        "session": request.session,
    }
    contexto.update(kwargs)
    return contexto

# ============ RUTA: INICIO ============
@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    festivales = db.listar_festivales()
    usuarios = db.listar_usuarios()
    entradas = db.listar_entradas()
    return templates.TemplateResponse("inicio.html", ctx(
        request,
        festivales=festivales,
        usuarios_count=len(usuarios),
        entradas_count=len(entradas),
    ))

# ============ RUTA: USUARIOS ============
@app.get("/usuarios", response_class=HTMLResponse)
def usuarios(request: Request):
    lista = db.listar_usuarios()
    return templates.TemplateResponse("usuarios.html", ctx(
        request,
        usuarios=lista,
    ))

# ============ RUTA: REGISTRO (GET) ============
@app.get("/registro", response_class=HTMLResponse)
def registro_form(request: Request):
    return templates.TemplateResponse("registro.html", ctx(request))

# ============ RUTA: REGISTRO (POST) ============
@app.post("/registro", response_class=HTMLResponse)
def registro(
    request: Request,
    nombre: str = Form(...),
    apellidos: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    tipo_documento: str = Form(...),
    numero_documento: str = Form(...),
    pais_emisor: str = Form(""),
):
    # Validaciones
    if not ValidadorDocumento.validar_email(email):
        return templates.TemplateResponse("registro.html", ctx(
            request, error="Email inválido"
        ))

    if not ValidadorDocumento.validar_documento_completo(tipo_documento, numero_documento, pais_emisor):
        return templates.TemplateResponse("registro.html", ctx(
            request, error="Documento inválido"
        ))

    # Comprobar duplicados
    usuarios_existentes = db.listar_usuarios()
    duplicado = es_nombre_duplicado(nombre, apellidos, usuarios_existentes)
    if duplicado:
        return templates.TemplateResponse("registro.html", ctx(
            request,
            error=f"Nombre similar a: {duplicado['similar_a']} (Jaccard: {duplicado['jaccard']}%, Levenshtein: {duplicado['levenshtein']}%)"
        ))

    # Crear usuario
    try:
        usuario = {
            "id": generar_id(),
            "nombre": nombre,
            "apellidos": apellidos,
            "email": email.lower(),
            "password_hash": hashear_password(password),
            "tipo_documento": tipo_documento,
            "numero_documento": numero_documento.upper(),
            "pais_emisor": pais_emisor or "España",
            "fecha_registro": datetime.now().isoformat(),
        }
        db.crear_usuario(usuario)
        return RedirectResponse("/", status_code=302)
    except ValueError as e:
        return templates.TemplateResponse("registro.html", ctx(
            request, error=str(e)
        ))

# ============ RUTA: LOGIN (GET) ============
@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request):
    return templates.TemplateResponse("login.html", ctx(request))

# ============ RUTA: LOGIN (POST) ============
@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
):
    usuario = db.obtener_usuario_por_email(email)
    if usuario:
        es_valida, necesita_migracion = verificar_password(password, usuario["password_hash"])
        if es_valida:
            # Migración transparente si el hash es antiguo
            if necesita_migracion:
                db.actualizar_password_hash(usuario["id"], hashear_password(password))
            # Guardar en sesión
            request.session["usuario_id"] = usuario["id"]
            request.session["usuario_nombre"] = usuario["nombre"]
            request.session["usuario_email"] = usuario["email"]
            return RedirectResponse("/", status_code=302)
    
    return templates.TemplateResponse("login.html", ctx(
        request, error="Credenciales inválidas"
    ))

# ============ RUTA: PERFIL ============
@app.get("/perfil", response_class=HTMLResponse)
def perfil(request: Request):
    if "usuario_id" not in request.session:
        return RedirectResponse("/login", status_code=302)
    usuario = db.obtener_usuario(request.session["usuario_id"])
    return templates.TemplateResponse("perfil.html", ctx(
        request, usuario=usuario
    ))

# ============ RUTA: MIS ENTRADAS ============
@app.get("/mis-entradas", response_class=HTMLResponse)
def mis_entradas(request: Request):
    if "usuario_id" not in request.session:
        return RedirectResponse("/login", status_code=302)
    entradas = db.listar_entradas_por_usuario(request.session["usuario_id"])
    return templates.TemplateResponse("mis_entradas.html", ctx(
        request, entradas=entradas
    ))

# ============ RUTA: CARRITO ============
@app.get("/carrito", response_class=HTMLResponse)
def carrito(request: Request):
    return templates.TemplateResponse("carrito.html", ctx(request))

# ============ RUTA: CERRAR SESIÓN ============
@app.get("/cerrar-sesion", response_class=HTMLResponse)
def cerrar_sesion(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=302)

# ============ RUTA: EDITAR USUARIO (GET) ============
@app.get("/editar/{usuario_id}", response_class=HTMLResponse)
def editar_form(request: Request, usuario_id: str):
    if "usuario_id" not in request.session:
        return RedirectResponse("/login", status_code=302)
    usuario = db.obtener_usuario(usuario_id)
    if not usuario:
        return RedirectResponse("/usuarios", status_code=302)
    return templates.TemplateResponse("editar.html", ctx(
        request, usuario=usuario
    ))

# ============ RUTA: EDITAR USUARIO (POST) ============
@app.post("/editar/{usuario_id}", response_class=HTMLResponse)
def editar(
    request: Request,
    usuario_id: str,
    nombre: str = Form(...),
    apellidos: str = Form(...),
    email: str = Form(...),
    tipo_documento: str = Form(...),
    numero_documento: str = Form(...),
    pais_emisor: str = Form(""),
):
    if "usuario_id" not in request.session:
        return RedirectResponse("/login", status_code=302)
    
    try:
        usuario = db.obtener_usuario(usuario_id)
        usuario["nombre"] = nombre
        usuario["apellidos"] = apellidos
        usuario["email"] = email.lower()
        usuario["tipo_documento"] = tipo_documento
        usuario["numero_documento"] = numero_documento.upper()
        usuario["pais_emisor"] = pais_emisor or "España"
        db.actualizar_usuario(usuario)
        return RedirectResponse("/usuarios", status_code=302)
    except ValueError as e:
        return templates.TemplateResponse("editar.html", ctx(
            request, usuario=usuario, error=str(e)
        ))

# ============ RUTA: ELIMINAR USUARIO ============
@app.get("/eliminar/{usuario_id}", response_class=HTMLResponse)
def eliminar(request: Request, usuario_id: str):
    if "usuario_id" not in request.session:
        return RedirectResponse("/login", status_code=302)
    db.eliminar_usuario(usuario_id)
    return RedirectResponse("/usuarios", status_code=302)

# ============ RUTA: COMPRAR ENTRADA (GET) ============
@app.get("/comprar/{festival_id}", response_class=HTMLResponse)
def formulario_compra(request: Request, festival_id: str):
    festival = db.obtener_festival(festival_id)
    if not festival:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("compra.html", ctx(
        request, festival=festival
    ))

# ============ RUTA: PROCESAR COMPRA (POST) ============
@app.post("/comprar/{festival_id}", response_class=HTMLResponse)
def procesar_compra(
    request: Request,
    festival_id: str,
    tipo: str = Form(...),
    nombre_asistente: str = Form(""),
    apellidos_asistente: str = Form(""),
    pais_asistente: str = Form(""),
    tipo_documento_asistente: str = Form(""),
    numero_documento_asistente: str = Form(""),
    pais_emisor_asistente: str = Form(""),
):
    if "usuario_id" not in request.session:
        return RedirectResponse("/login", status_code=302)
    
    festival = db.obtener_festival(festival_id)
    if not festival:
        return RedirectResponse("/", status_code=302)
    
    # Verificar aforo
    if festival["entradas_vendidas"] >= festival["aforo"]:
        return templates.TemplateResponse("compra.html", ctx(
            request, festival=festival, error="No hay entradas disponibles"
        ))
    
    # Precios según tipo
    precios = {"General": 50.0, "VIP": 120.0, "Infantil": 25.0}
    precio = precios.get(tipo, 50.0)
    
    # Crear asistente si hay datos
    asistente_id = None
    if nombre_asistente and apellidos_asistente:
        asistente = {
            "id": generar_id(),
            "nombre": nombre_asistente,
            "apellidos": apellidos_asistente,
            "pais": pais_asistente or "España",
            "tipo_documento": tipo_documento_asistente or "DNI",
            "numero_documento": numero_documento_asistente.upper() if numero_documento_asistente else "",
            "pais_emisor": pais_emisor_asistente or "",
            "usuario_id": request.session["usuario_id"],
        }
        db.crear_asistente(asistente)
        asistente_id = asistente["id"]
    
    # Crear entrada
    entrada = {
        "id": generar_id(),
        "tipo": tipo,
        "precio": precio,
        "usuario_comprador_id": request.session["usuario_id"],
        "asistente_id": asistente_id,
        "festival_id": festival_id,
        "estado": "Vendida",
        "fecha_compra": datetime.now().isoformat(),
    }
    db.crear_entrada(entrada)
    
    # Actualizar carrito en sesión
    if "carrito" not in request.session:
        request.session["carrito"] = []
    request.session["carrito"].append(entrada["id"])
    request.session["carrito_cantidad"] = len(request.session["carrito"])
    
    return RedirectResponse("/carrito", status_code=302)

# ============ RUTA: MENSAJE ============
@app.get("/mensaje", response_class=HTMLResponse)
def mensaje(request: Request, texto: str = ""):
    return templates.TemplateResponse("mensaje.html", ctx(
        request, texto=texto
    ))

# ============ EJECUCIÓN ============
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)