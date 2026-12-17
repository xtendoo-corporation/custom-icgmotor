/*
 * Cliente de ejemplo de la API de ICG Motor (Odoo) para Harbour.
 *
 * - HTTP: WinHTTP vía OLE (Windows, sin librerías externas).
 * - JSON: hb_jsonEncode() / hb_jsonDecode() de Harbour.
 *
 * Compilar:   hbmk2 icgmotor_api.prg hbwin.hbc
 *
 * Contrato completo de la API: icgmotor_product_api/README_API.md
 */

#define ICG_URL   "https://icgmotor.xtd.es/api/icgmotor/v1"
#define ICG_LOTE  100          // elementos por petición (máx. 500; 100 recomendado)

REQUEST HB_CODEPAGE_ESWIN

STATIC s_cToken := ""

PROCEDURE Main()

   LOCAL hResp, aFamilias, aArticulos

   // Codepage del programa. Con WinHTTP la conversión a/desde UTF-8 la hace
   // Windows, pero el programa debe trabajar en un codepage Windows (ESWIN),
   // no en uno DOS (ES850), para que los acentos y las eñes lleguen bien.
   hb_cdpSelect( "ESWIN" )

   // El token se crea en Odoo: Ajustes > Técnico > API ICG Motor > Tokens.
   // En un programa real, leerlo de un .ini o de la configuración.
   s_cToken := "PEGAR_AQUI_EL_TOKEN"

   // 1) Test de conexión
   hResp := IcgApi_Call( "GET", "/connection/test" )
   IF ! hResp[ "success" ]
      ? "Error de conexión:", hResp[ "code" ], "-", hResp[ "message" ]
      RETURN
   ENDIF
   ? "Conectado como", hResp[ "usuario" ], "en", hResp[ "compania" ]

   // 2) Familias (las padre antes que las hijas)
   aFamilias := { ;
      { "codigo" => "01",   "nombre" => "Motor" }, ;
      { "codigo" => "0101", "nombre" => "Filtros", "codigo_padre" => "01" } }
   IcgApi_EnviarLotes( "/families", "familias", aFamilias )

   // 2b) Tipos de artículo (CCODTIP), también antes que los artículos
   IcgApi_EnviarLotes( "/types", "tipos", { ;
      { "codigo" => "R", "nombre" => "Recambio" }, ;
      { "codigo" => "A", "nombre" => "Accesorio" } } )

   // 3) Artículos. Con la tabla de GESTOOL abierta (alias "ARTICULO"):
   //       SincronizarArticulos( "ARTICULO" )          // todos
   //       SincronizarArticulos( "ARTICULO", dUltima )  // solo los cambiados
   //    Ejemplo con datos fijos: Solo se modifican los campos que se envían.
   aArticulos := { ;
      { "referencia"     => "282119", ;
        "nombre"         => "Regulador EFEL", ;
        "familia"        => "0101", ;
        "codigo_barras"  => "8400000000017", ;
        "tipo"           => "almacenable", ;
        "precio_venta"   => 41.09, ;
        "precio_coste"   => 18.68, ;
        "porcentaje_iva" => 21, ;
        "disponible_tpv" => .T. }, ;
      { "referencia" => "282121", "precio_venta" => 3.60 }, ;  // solo precio
      { "referencia" => "OBSOLETO-1", "activo" => .F. } }       // baja

   IcgApi_EnviarLotes( "/products", "articulos", aArticulos )

   RETURN


/*
 * Envía a Odoo los artículos de GESTOOL del área cAlias.
 * Con dDesde, solo los modificados desde esa fecha (campo dFecChg).
 *
 * Antes deben haberse enviado las familias (/families) y los tipos de
 * artículo (/types) que usen estos artículos.
 */
FUNCTION SincronizarArticulos( cAlias, dDesde )

   LOCAL aArticulos := {}

   ( cAlias )->( dbGoTop() )
   DO WHILE ! ( cAlias )->( Eof() )
      IF dDesde == NIL .OR. ( cAlias )->dFecChg >= dDesde
         AAdd( aArticulos, ( cAlias )->( ArticuloGestool() ) )
      ENDIF
      ( cAlias )->( dbSkip() )
   ENDDO

   IF Empty( aArticulos )
      RETURN .T.
   ENDIF

   RETURN IcgApi_EnviarLotes( "/products", "articulos", aArticulos )


/*
 * Convierte el registro actual de la tabla de artículos de GESTOOL en el
 * hash que espera POST /products. Llamar con el área ya seleccionada:
 *    ( cAlias )->( ArticuloGestool() )
 */
FUNCTION ArticuloGestool()

   LOCAL h := { => }

   // --- Identificación ---
   h[ "referencia" ] := AllTrim( FIELD->Codigo )
   h[ "nombre" ]     := AllTrim( FIELD->Nombre )
   h[ "activo" ]     := ! FIELD->lObs

   // Tipo Odoo: los artículos de GESTOOL son recambios con stock. Si algún
   // CCODTIP corresponde a mano de obra, enviar aquí "servicio".
   h[ "tipo" ] := "almacenable"

   // --- Clasificación (vacío = no se envía) ---
   IF ! Empty( FIELD->FAMILIA )
      h[ "familia" ] := AllTrim( FIELD->FAMILIA )
   ENDIF
   IF ! Empty( FIELD->CCODTIP )
      h[ "tipo_articulo" ] := AllTrim( FIELD->CCODTIP )
   ENDIF
   IF ! Empty( FIELD->CODEBAR )
      h[ "codigo_barras" ] := AllTrim( FIELD->CODEBAR )
   ENDIF

   // --- Precios e IVA ---
   h[ "precio_venta" ]   := FIELD->pVenta1          // sin IVA
   h[ "precio_coste" ]   := FIELD->pCosto
   h[ "porcentaje_iva" ] := FIELD->TIPOIVA          // 21, 10, 4, 0

   // --- Proveedor habitual (referencia del contacto en Odoo) ---
   IF ! Empty( FIELD->CPRVHAB )
      h[ "proveedor" ] := AllTrim( FIELD->CPRVHAB )
   ENDIF

   // --- Descripciones ---
   h[ "descripcion_venta" ]   := AllTrim( FIELD->DESCRIP )
   h[ "descripcion_interna" ] := AllTrim( FIELD->MDESTEC )

   // --- Logística ---
   h[ "peso" ]               := FIELD->NPESOKG      // kg
   h[ "volumen" ]            := FIELD->NVOLUMEN     // m³
   h[ "largo" ]              := FIELD->NLNGART
   h[ "alto" ]               := FIELD->NALTART
   h[ "ancho" ]              := FIELD->NANCART
   h[ "unidad_dimensiones" ] := "cm"                // "mm", "cm" o "m"

   // --- Lotes: LLOTE puede ser lógico o "S"/"N" ---
   IF h[ "tipo" ] == "almacenable"
      h[ "control_lotes" ] := iif( ValType( FIELD->LLOTE ) == "L", ;
                                   FIELD->LLOTE, Upper( FIELD->LLOTE ) == "S" )
   ENDIF

   RETURN h


/*
 * Envía aItems en lotes de ICG_LOTE a cRuta, dentro de { cClave => {...} }.
 * Muestra los elementos con error. Devuelve .T. si todo fue bien.
 */
FUNCTION IcgApi_EnviarLotes( cRuta, cClave, aItems )

   LOCAL nIni, nFin, n, aLote, hResp, hRes
   LOCAL lOk := .T.

   FOR nIni := 1 TO Len( aItems ) STEP ICG_LOTE

      nFin  := Min( nIni + ICG_LOTE - 1, Len( aItems ) )
      aLote := {}
      FOR n := nIni TO nFin
         AAdd( aLote, aItems[ n ] )
      NEXT

      hResp := IcgApi_Call( "POST", cRuta, { cClave => aLote } )

      IF hResp[ "_http" ] != 200
         // 400: petición mal formada; 401: token; 0/500: red o servidor.
         // En 0/500 el lote se puede reintentar más tarde tal cual.
         ? "Lote", hb_ntos( nIni ), "-", hb_ntos( nFin ), "rechazado:", ;
            hb_ntos( hResp[ "_http" ] ), hResp[ "code" ], "-", hResp[ "message" ]
         RETURN .F.
      ENDIF

      ? cRuta, "creados:", hb_ntos( hResp[ "creados" ] ), ;
         "actualizados:", hb_ntos( hResp[ "actualizados" ] ), ;
         "sin cambios:", hb_ntos( hResp[ "sin_cambios" ] ), ;
         "errores:", hb_ntos( hResp[ "errores" ] ), ;
         "con avisos:", hb_ntos( hb_HGetDef( hResp, "con_avisos", 0 ) )

      FOR EACH hRes IN hResp[ "resultados" ]
         IF hb_HHasKey( hRes, "avisos" )
            AEval( hRes[ "avisos" ], {| c | QOut( "  Aviso en", ;
               hb_CStr( hb_HGetDef( hRes, "referencia", hb_HGetDef( hRes, "codigo", "" ) ) ), ;
               "->", c ) } )
         ENDIF
         IF hRes[ "resultado" ] == "error"
            lOk := .F.
            ? "  Error en", ;
               hb_CStr( hb_HGetDef( hRes, "referencia", hb_HGetDef( hRes, "codigo", "" ) ) ), ;
               "->", hRes[ "mensaje" ]
         ENDIF
      NEXT

   NEXT

   RETURN lOk


/*
 * Llamada genérica a la API.
 * Devuelve siempre un hash con al menos "success", "code", "message" y
 * "_http" (código HTTP; 0 si no hubo respuesta).
 */
FUNCTION IcgApi_Call( cMetodo, cRuta, hDatos )

   LOCAL oHttp, oErr, cResp := "", hResp := NIL
   LOCAL nStatus := 0, cErrRed := NIL

   BEGIN SEQUENCE WITH {| e | Break( e ) }

      oHttp := win_oleCreateObject( "WinHttp.WinHttpRequest.5.1" )
      // Timeouts en ms: resolución DNS, conexión, envío, recepción
      oHttp:SetTimeouts( 10000, 10000, 30000, 120000 )
      oHttp:Open( cMetodo, ICG_URL + cRuta, .F. )
      oHttp:SetRequestHeader( "Authorization", "Bearer " + s_cToken )
      oHttp:SetRequestHeader( "Accept", "application/json" )

      IF hDatos != NIL
         oHttp:SetRequestHeader( "Content-Type", "application/json; charset=utf-8" )
         oHttp:Send( hb_jsonEncode( hDatos ) )
      ELSE
         oHttp:Send()
      ENDIF

      nStatus := oHttp:Status
      cResp   := oHttp:ResponseText

   RECOVER USING oErr
      cErrRed := iif( HB_ISOBJECT( oErr ), oErr:Description, "Error de comunicación" )
   END SEQUENCE

   IF cErrRed != NIL
      RETURN { "success" => .F., "code" => "NETWORK_ERROR", ;
               "message" => cErrRed, "_http" => 0 }
   ENDIF

   IF Empty( cResp ) .OR. hb_jsonDecode( cResp, @hResp ) == 0 .OR. ! HB_ISHASH( hResp )
      hResp := { "success" => .F., "code" => "INVALID_RESPONSE", ;
                 "message" => "Respuesta no válida (HTTP " + hb_ntos( nStatus ) + ")" }
   ENDIF
   hResp[ "_http" ] := nStatus

   RETURN hResp
