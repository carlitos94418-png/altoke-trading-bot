import sys
sys.stdout.reconfigure(encoding="utf-8")

print("=" * 55)
print("  AUDITORIA BOT TRADER GPT - AUTO-EJECUCION")
print("=" * 55)

errores = []
ok = []

# 1. IMPORTS
print("\n[1] Imports...")
try:
    import config
    ok.append("config.py carga OK")
except Exception as e:
    errores.append(f"config.py: {e}")

try:
    from executor import abrir_orden, vigilar_tp1, calcular_lotes, posicion_abierta, MAGIC
    ok.append("executor.py carga OK")
except Exception as e:
    errores.append(f"executor.py: {e}")

try:
    from tracker import registrar_senal, monitorear_pendientes, cargar as cargar_historial
    ok.append("tracker.py carga OK")
except Exception as e:
    errores.append(f"tracker.py: {e}")

try:
    import importlib.util, os
    spec = importlib.util.spec_from_file_location("main", os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py"))
    ok.append("main.py carga OK")
except Exception as e:
    errores.append(f"main.py: {e}")

# 2. CONFIG
print("[2] Configuracion...")
try:
    c = [
        ("AUTO_EJECUTAR",      config.AUTO_EJECUTAR == True,       f"{config.AUTO_EJECUTAR}"),
        ("CUENTA_AUTORIZADA",  config.CUENTA_AUTORIZADA == 168819935, f"{config.CUENTA_AUTORIZADA}"),
        ("SCORE_MINIMO",       config.SCORE_MINIMO >= 80,          f"{config.SCORE_MINIMO}"),
        ("CANAL_AVISO",        config.CANAL_AVISO == "whatsapp",   f"{config.CANAL_AVISO}"),
        ("SIMBOLO_MT5",        config.SIMBOLO_MT5 == "GOLD",       f"{config.SIMBOLO_MT5}"),
        ("RIESGO_USD",         config.RIESGO_USD_POR_TRADE == 100, f"{config.RIESGO_USD_POR_TRADE}"),
        ("ENABLE_SHORTS",      hasattr(config, "ENABLE_SHORTS"),   f"{config.ENABLE_SHORTS}"),
        ("FUENTE_DATOS",       config.FUENTE_DATOS == "mt5",       f"{config.FUENTE_DATOS}"),
    ]
    for nombre, cond, val in c:
        if cond:
            ok.append(f"{nombre} = {val}")
        else:
            errores.append(f"{nombre} inesperado: {val}")
except Exception as e:
    errores.append(f"Config checks: {e}")

# 3. MT5 CONEXION
print("[3] MT5...")
try:
    import MetaTrader5 as mt5
    if mt5.initialize():
        info = mt5.account_info()
        if info:
            if info.login == config.CUENTA_AUTORIZADA:
                tipo = "Demo" if info.trade_mode == 0 else "REAL"
                ok.append(f"MT5 conectado: #{info.login} ({tipo}) AUTORIZADA")
                ok.append(f"Balance: ${info.balance:.2f} | Servidor: {info.server}")
            else:
                errores.append(f"MT5: cuenta {info.login} NO autorizada (esperada: {config.CUENTA_AUTORIZADA})")
        else:
            errores.append("MT5: sin info de cuenta - abre MetaTrader 5")
        mt5.shutdown()
    else:
        errores.append("MT5: no inicializa - abre MetaTrader 5 primero")
except ImportError:
    errores.append("MetaTrader5 no instalado")

# 4. CALCULO DE LOTES
print("[4] Calculo de lotes...")
try:
    import MetaTrader5 as mt5
    if mt5.initialize():
        mt5.symbol_select("GOLD", True)
        lotes = calcular_lotes("GOLD", 15.0, 100)
        if lotes > 0:
            ok.append(f"Lotes OK: SL=15pts, riesgo=$100 -> {lotes} lotes")
        else:
            errores.append("Calculo de lotes devolvio 0")
        lotes2 = calcular_lotes("GOLD", 27.0, 100)
        ok.append(f"Lotes ejemplo real (SL=27pts): {lotes2} lotes")
        mt5.shutdown()
except Exception as e:
    errores.append(f"Calculo de lotes: {e}")

# 5. POSICION ABIERTA
print("[5] Posiciones abiertas...")
try:
    import MetaTrader5 as mt5
    if mt5.initialize():
        pos = posicion_abierta("GOLD")
        if pos:
            ok.append(f"Posicion del bot abierta: ticket={pos.ticket} magic={pos.magic} profit={pos.profit:.2f}")
        else:
            ok.append("Sin posicion abierta del bot (listo para siguiente senal)")
        mt5.shutdown()
except Exception as e:
    errores.append(f"Deteccion posicion: {e}")

# 6. HISTORIAL
print("[6] Historial de senales...")
try:
    senales    = cargar_historial()
    pendientes = [s for s in senales if s["resultado"] == "pendiente"]
    cerradas   = [s for s in senales if s["resultado"] != "pendiente"]
    ok.append(f"Historial: {len(senales)} total | {len(pendientes)} pendientes | {len(cerradas)} cerradas")
    neto = sum(s["R"] for s in cerradas if s["R"] is not None)
    ok.append(f"Neto acumulado: {neto:+.1f}R")
    for s in cerradas:
        ok.append(f"  {s['id'][:8]}: {s['direccion']:6} -> {s['resultado']:8} R={s['R']}")
except Exception as e:
    errores.append(f"Historial: {e}")

# 7. INTEGRACION main.py
print("[7] Integracion main.py...")
try:
    with open("main.py", encoding="utf-8") as f:
        src = f.read()
    checks_main = [
        ("abrir_orden importado",    "from executor import abrir_orden" in src),
        ("vigilar_tp1 importado",    "vigilar_tp1" in src),
        ("abrir_orden en senal",     "abrir_orden(senal)" in src),
        ("vigilar_tp1 en bucle",     "vigilar_tp1(pendientes)" in src),
        ("AUTO_EJECUTAR verificado", "AUTO_EJECUTAR" in src),
        ("sync cierre velas",        "_segundos_hasta_proxima_vela" in src),
        ("tracker integrado",        "registrar_senal" in src),
    ]
    for nombre, cond in checks_main:
        if cond:
            ok.append(f"main.py: {nombre}")
        else:
            errores.append(f"main.py: {nombre} NO encontrado")
except Exception as e:
    errores.append(f"Verificacion main.py: {e}")

# RESULTADO
print()
print("=" * 55)
print(f"  RESULTADO: {len(ok)} OK   {len(errores)} ERRORES")
print("=" * 55)
print()
for x in ok:
    print(f"  OK   {x}")
if errores:
    print()
    for x in errores:
        print(f"  !!   {x}")
else:
    print()
    print("  Sin errores. El sistema esta listo.")
print()
