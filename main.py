from fastapi import FastAPI, Request, Form, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from datetime import datetime
from modelos import (
    db, ValidadorDocumento, hashear_password, verificar_password,
    generar_id, distancia_levenshtein, similitud_jaccard, es_nombre_duplicado
)

app = FastAPI(title="SOINU Festival")
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")

PRECIOS = {"GENERAL": 30.0, "VIP": 75.0, "INFANTIL": 15.0}

# ============ INICIO ============
@app.get("/", response_class=HTMLResponse)
def inicio(request: Request):
    festivales = db.listar_festivales()
    usuarios = db.listar_usuarios()
    entradas = db.listar_entradas()
    return templates.TemplateResponse(request, "inicio.html", {
        "festivales": festivales,
        "usuarios_count": len(usuarios),
        "entradas_count": len(entradas)
    })

# ============ REGISTRO (ALTA) ============
@app.get("/registro", response_class=HTMLResponse)
def formulario_registro(request: Request):
    return templates.TemplateResponse(request, "registro.html", {})

@app.post("/registro")
def registrar_usuario(
    request: Request,
    nombre: str = Form(...),
    apellidos: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    tipo_documento: str = Form(...),
    numero_documento: str = Form(...),
    pais_emisor: str = Form("")
):
    errores = []
    
    # 1. Validar email
    if not ValidadorDocumento.validar_email(email):
        errores.append("Email no válido")
    
    # 2. Validar contraseña
    if len(password) < 6:
        errores.append("La contraseña debe tener al menos 6 caracteres")
    
    # 3. Validar documento (DNI/NIE/Pasaporte/Otro)
    if not ValidadorDocumento.validar_documento_completo(tipo_documento, numero_documento, pais_emisor):
        errores.append(f"Número de {tipo_documento} no válido")
    
    # 4. Comprobar email duplicado (UNIQUE en BD)
    if db.obtener_usuario_por_email(email):
        errores.append("Ya existe un usuario con ese email")
    
    # 5. Comprobar documento duplicado (UNIQUE en BD)
    if db.obtener_usuario_por_documento(tipo_documento, numero_documento):
        errores.append(f"Ya existe un usuario con ese {tipo_documento}")
    
    # 6. Comprobar nombre similar con Jaccard + Levenshtein
    usuarios_existentes = db.listar_usuarios()
    nombres_existentes = [{"nombre": u["nombre"], "apellidos": u["apellidos"]} for u in usuarios_existentes]
    duplicado = es_nombre_duplicado(nombre, apellidos, nombres_existentes, umbral_jaccard=70.0)
    if duplicado:
        errores.append(
            f"Nombre muy similar a '{duplicado['similar_a']}' "
            f"(Jaccard: {duplicado['jaccard']}%, Levenshtein: {duplicado['levenshtein']}%)"
        )
    
    if errores:
        return templates.TemplateResponse(request, "registro.html", {
            "error": " | ".join(errores)
        }, status_code=400)
    
    # Crear usuario
    pais_final = pais_emisor.strip() if tipo_documento not in ['DNI', 'NIE'] else "España"
    
    usuario = {
        'id': generar_id(),
        'nombre': nombre.strip(),
        'apellidos': apellidos.strip(),
        'email': email.strip().lower(),
        'password_hash': hashear_password(password),
        'tipo_documento': tipo_documento,
        'numero_documento': numero_documento.upper().strip(),
        'pais_emisor': pais_final,
        'fecha_registro': datetime.now().isoformat()
    }
    
    try:
        db.crear_usuario(usuario)
    except ValueError as e:
        return templates.TemplateResponse(request, "registro.html", {
            "error": str(e)
        }, status_code=400)
    
    return RedirectResponse("/usuarios?ok=creado", status_code=303)

# ============ LISTAR USUARIOS (CONSULTA + BUSCAR + ORDENAR) ============
@app.get("/usuarios", response_class=HTMLResponse)
def listar_usuarios(request: Request, ok: str = "", q: str = "", orden: str = "nombre"):
    success_map = {
        "creado": "Usuario creado correctamente",
        "editado": "Usuario actualizado correctamente",
        "eliminado": "Usuario eliminado correctamente"
    }
    
    usuarios = db.listar_usuarios(orden=orden, busqueda=q)
    
    return templates.TemplateResponse(request, "usuarios.html", {
        "usuarios": usuarios,
        "success": success_map.get(ok, ""),
        "q": q,
        "orden": orden
    })

# ============ EDITAR USUARIO (MODIFICACIÓN) ============
@app.get("/usuarios/{usuario_id}/editar", response_class=HTMLResponse)
def formulario_editar(request: Request, usuario_id: str):
    usuario = db.obtener_usuario(usuario_id)
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    return templates.TemplateResponse(request, "editar.html", {
        "usuario": usuario
    })

@app.post("/usuarios/{usuario_id}/editar")
def editar_usuario(
    request: Request,
    usuario_id: str,
    nombre: str = Form(...),
    apellidos: str = Form(...),
    email: str = Form(...),
    password: str = Form(""),
    tipo_documento: str = Form(...),
    numero_documento: str = Form(...),
    pais_emisor: str = Form("")
):
    usuario = db.obtener_usuario(usuario_id)
    if not usuario:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    errores = []
    
    if not ValidadorDocumento.validar_email(email):
        errores.append("Email no válido")
    if password and len(password) < 6:
        errores.append("La contraseña debe tener al menos 6 caracteres")
    if not ValidadorDocumento.validar_documento_completo(tipo_documento, numero_documento, pais_emisor):
        errores.append(f"Número de {tipo_documento} no válido")
    
    # Comprobar email duplicado (excluyendo el propio usuario)
    otro_email = db.obtener_usuario_por_email(email)
    if otro_email and otro_email['id'] != usuario_id:
        errores.append("Ya existe otro usuario con ese email")
    
    # Comprobar documento duplicado
    otro_doc = db.obtener_usuario_por_documento(tipo_documento, numero_documento)
    if otro_doc and otro_doc['id'] != usuario_id:
        errores.append(f"Ya existe otro usuario con ese {tipo_documento}")
    
    if errores:
        return templates.TemplateResponse(request, "editar.html", {
            "usuario": usuario,
            "error": " | ".join(errores)
        }, status_code=400)
    
    pais_final = pais_emisor.strip() if tipo_documento not in ['DNI', 'NIE'] else "España"
    password_hash = hashear_password(password) if password else usuario['password_hash']
    
    usuario_actualizado = {
        'id': usuario_id,
        'nombre': nombre.strip(),
        'apellidos': apellidos.strip(),
        'email': email.strip().lower(),
        'password_hash': password_hash,
        'tipo_documento': tipo_documento,
        'numero_documento': numero_documento.upper().strip(),
        'pais_emisor': pais_final
    }
    
    try:
        db.actualizar_usuario(usuario_actualizado)
    except ValueError as e:
        return templates.TemplateResponse(request, "editar.html", {
            "usuario": usuario,
            "error": str(e)
        }, status_code=400)
    
    return RedirectResponse("/usuarios?ok=editado", status_code=303)

# ============ ELIMINAR USUARIO (BAJA) ============
@app.post("/usuarios/{usuario_id}/eliminar")
def eliminar_usuario(usuario_id: str):
    if db.eliminar_usuario(usuario_id):
        return RedirectResponse("/usuarios?ok=eliminado", status_code=303)
    raise HTTPException(status_code=404, detail="Usuario no encontrado")

# ============ COMPRA DE ENTRADAS ============
@app.get("/comprar/{festival_id}", response_class=HTMLResponse)
def formulario_compra(request: Request, festival_id: str):
    festival = db.obtener_festival(festival_id)
    if not festival:
        raise HTTPException(status_code=404, detail="Festival no encontrado")
    return templates.TemplateResponse(request, "compra.html", {
        "festival": festival
    })

@app.post("/comprar/{festival_id}")
def procesar_compra(
    request: Request,
    festival_id: str,
    tipo_entrada: str = Form(...),
    tipo_comprador: str = Form("yo"),
    asistente_nombre: str = Form(""),
    asistente_apellidos: str = Form(""),
    asistente_pais: str = Form(""),
    asistente_tipo_doc: str = Form(""),
    asistente_numero_doc: str = Form(""),
    asistente_pais_emisor: str = Form("")
):
    festival = db.obtener_festival(festival_id)
    if not festival:
        raise HTTPException(status_code=404, detail="Festival no encontrado")
    
    disponibles = festival['aforo'] - festival['entradas_vendidas']
    if disponibles <= 0:
        return templates.TemplateResponse(request, "compra.html", {
            "festival": festival,
            "error": "Evento agotado"
        }, status_code=400)
    
    asistente_id = None
    
    if tipo_comprador == "otro":
        errores = []
        if not asistente_nombre.strip():
            errores.append("Nombre del asistente obligatorio")
        if not ValidadorDocumento.validar_documento_completo(
            asistente_tipo_doc, asistente_numero_doc, asistente_pais_emisor
        ):
            errores.append("Documento del asistente no válido")
        
        if errores:
            return templates.TemplateResponse(request, "compra.html", {
                "festival": festival,
                "error": " | ".join(errores)
            }, status_code=400)
        
        pais_final = asistente_pais_emisor.strip() if asistente_tipo_doc not in ['DNI', 'NIE'] else "España"
        
        asistente = {
            'id': generar_id(),
            'nombre': asistente_nombre.strip(),
            'apellidos': asistente_apellidos.strip(),
            'pais': asistente_pais.strip(),
            'tipo_documento': asistente_tipo_doc,
            'numero_documento': asistente_numero_doc.upper().strip(),
            'pais_emisor': pais_final,
            'usuario_id': None
        }
        db.crear_asistente(asistente)
        asistente_id = asistente['id']
    
    precio = PRECIOS.get(tipo_entrada, 30.0)
    
    entrada = {
        'id': generar_id(),
        'tipo': tipo_entrada,
        'precio': precio,
        'usuario_comprador_id': 'anonimo',
        'asistente_id': asistente_id,
        'festival_id': festival_id,
        'estado': 'Vendida',
        'fecha_compra': datetime.now().isoformat()
    }
    db.crear_entrada(entrada)
    db.incrementar_entradas_vendidas(festival_id)
    
    return RedirectResponse("/?ok=comprado", status_code=303)

# ============ API REST ============
@app.get("/api/usuarios")
def api_listar_usuarios():
    return db.listar_usuarios()

@app.get("/api/usuarios/{usuario_id}")
def api_obtener_usuario(usuario_id: str):
    usuario = db.obtener_usuario(usuario_id)
    if not usuario:
        raise HTTPException(status_code=404, detail="No encontrado")
    return usuario

@app.get("/api/festivales")
def api_listar_festivales():
    return db.listar_festivales()

@app.get("/api/entradas")
def api_listar_entradas():
    return db.listar_entradas()