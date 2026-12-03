// ============================================
// VALIDADOR DE DOCUMENTOS - SOINU
// ============================================

const ValidadorDocumento = {
    
    // Validar DNI español
    validarDNI: function(dni) {
        const d = dni.toUpperCase().trim();
        const regex = /^\d{8}[A-Z]$/;
        if (!regex.test(d)) return false;
        
        const letras = "TRWAGMYFPDXBNJZSQVHLCKE";
        const numero = parseInt(d.substring(0, 8));
        const letra = d.substring(8);
        return letras[numero % 23] === letra;
    },
    
    // Validar NIE español
    validarNIE: function(nie) {
        const n = nie.toUpperCase().trim();
        const regex = /^[XYZ]\d{7}[A-Z]$/;
        if (!regex.test(n)) return false;
        
        const letras = "TRWAGMYFPDXBNJZSQVHLCKE";
        const equivalencias = { 'X': 0, 'Y': 1, 'Z': 2 };
        const numero = equivalencias[n.substring(0, 1)] * 10000000 + parseInt(n.substring(1, 8));
        const letra = n.substring(8);
        return letras[numero % 23] === letra;
    },
    
    // Validar pasaporte
    validarPasaporte: function(pasaporte) {
        const p = pasaporte.toUpperCase().trim();
        return /^[A-Z0-9]{6,9}$/.test(p);
    },
    
    // Validar documento extranjero
    validarOtro: function(documento, pais) {
        const d = documento.toUpperCase().trim();
        return /^[A-Z0-9]{5,20}$/.test(d) && pais && pais.trim() !== '';
    },
    
    // Validar según tipo
    validar: function(tipo, numero, pais) {
        switch(tipo) {
            case 'DNI': return this.validarDNI(numero);
            case 'NIE': return this.validarNIE(numero);
            case 'PASAPORTE': return this.validarPasaporte(numero);
            case 'OTRO': return this.validarOtro(numero, pais);
            default: return false;
        }
    },
    
    // Validar email
    validarEmail: function(email) {
        return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
    }
};

// ============================================
// AUTO-VALIDACIÓN DEL FORMULARIO
// ============================================

document.addEventListener('DOMContentLoaded', function() {
    const form = document.getElementById('form-registro') || document.getElementById('form-editar');
    if (!form) return;
    
    const tipoDoc = document.getElementById('tipo_documento');
    const paisEmisor = document.getElementById('pais_emisor');
    const numeroDoc = document.getElementById('numero_documento');
    
    // Mostrar/ocultar campo país según tipo de documento
    if (tipoDoc && paisEmisor) {
        tipoDoc.addEventListener('change', function() {
            const esEspanol = this.value === 'DNI' || this.value === 'NIE';
            paisEmisor.parentElement.style.display = esEspanol ? 'none' : 'block';
            paisEmisor.required = !esEspanol;
        });
        
        // Disparar el evento al cargar para establecer estado inicial
        tipoDoc.dispatchEvent(new Event('change'));
    }
    
    // Validación al enviar
    form.addEventListener('submit', function(e) {
        const errores = [];
        const email = document.getElementById('email');
        const password = document.getElementById('password');
        
        if (email && !ValidadorDocumento.validarEmail(email.value)) {
            errores.push('❌ Email no válido');
        }
        
        if (password && password.value.length < 6) {
            errores.push('❌ La contraseña debe tener al menos 6 caracteres');
        }
        
        if (tipoDoc && numeroDoc) {
            const tipo = tipoDoc.value;
            const numero = numeroDoc.value;
            const pais = paisEmisor ? paisEmisor.value : '';
            
            if (!ValidadorDocumento.validar(tipo, numero, pais)) {
                errores.push('❌ Número de ' + tipo + ' no válido');
            }
        }
        
        if (errores.length > 0) {
            e.preventDefault();
            alert('Errores en el formulario:\n\n' + errores.join('\n'));
        }
    });
});