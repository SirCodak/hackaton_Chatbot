"""Checks de la normalización para voz y del corte en frases, sin red. Correr: python -m tests.test_voz_HACKATON"""
from app.services.voz_HACKATON import Frases, numero, para_leer, pesos

# Números
casos = {
    0: "cero", 1: "uno", 16: "dieciséis", 21: "veintiuno", 22: "veintidós", 31: "treinta y uno", 100: "cien",
    101: "ciento uno", 115: "ciento quince", 500: "quinientos", 999: "novecientos noventa y nueve", 1000: "mil",
    1001: "mil uno", 2026: "dos mil veintiséis", 21000: "veintiún mil", 101000: "ciento un mil",
    1_000_000: "un millón", 2_000_000: "dos millones", 21_000_000: "veintiún millones",
    1_000_000_000: "mil millones", 999_999_999: "novecientos noventa y nueve millones novecientos noventa y nueve mil "
                                               "novecientos noventa y nueve",
}
for n, esperado in casos.items():
    assert numero(n) == esperado, (n, numero(n))

# Pesos: apócope y "de" en millones exactos
assert pesos(1) == "un peso" and pesos(21) == "veintiún pesos" and pesos(15000) == "quince mil pesos"
assert pesos(1_000_000) == "un millón de pesos" and pesos(1_500_000) == "un millón quinientos mil pesos"
assert pesos(2_000_000_000) == "dos mil millones de pesos"

# Texto completo
assert para_leer("Tienes $999.999.999 disponibles.") == \
    "Tienes novecientos noventa y nueve millones novecientos noventa y nueve mil novecientos noventa y nueve pesos disponibles."
assert para_leer("Cobro de $15.000 a juan@test.cl") == "Cobro de quince mil pesos a juan arroba test punto cl"
assert para_leer("Pagaste $ 1.000.000 CLP") == "Pagaste un millón de pesos"
assert para_leer("Egreso de -$5.000") == "Egreso de menos cinco mil pesos"
assert para_leer("Son 15.000 pesos") == "Son quince mil pesos"
assert para_leer("El 06-12-2026 vendiste 1.234 veces") == "El seis de diciembre de dos mil veintiséis vendiste mil doscientos treinta y cuatro veces"
assert para_leer("Desde el 01/12/2026") == "Desde el primero de diciembre de dos mil veintiséis"
assert para_leer("Comisión de 3,5% y 12%") == "Comisión de tres coma cinco por ciento y doce por ciento"
assert para_leer("Paga aquí: https://des.payku.cl/x?id=1") == "Paga aquí: el link"
assert para_leer("**Listo**\n- Juan: $5.000\n- Ana: $7.500") == "Listo. Juan: cinco mil pesos. Ana: siete mil quinientos pesos."
assert para_leer("Tienes 3 ventas") == "Tienes 3 ventas"  # números chicos los lee bien la voz

# Frases: no corta montos partidos, sí al final de cada frase
f = Frases()
assert f.agregar("Tienes $15") == [] and f.agregar(".000 en tu wallet") == []
assert f.agregar(". Además") == ["Tienes $15.000 en tu wallet."]
assert f.agregar(" vendiste poco.\n1. ") == ["Además vendiste poco."]
assert f.agregar("Juan pagó") == [] and f.cerrar() == ["1. Juan pagó"]
assert Frases().agregar("Hola " * 30 + ", y sigue") != []  # frase larga sin punto: corta en la coma

print("ok")
