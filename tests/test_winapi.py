import pytest

from screentime.winapi import friendly_name, script_name


@pytest.mark.parametrize("exe,cmd,expected", [
    ("python.exe", ["python", "C:/apps/polarchivous.py"], "Polarchivous"),
    ("pythonw.exe", ["pythonw", "-u", "D:\tools\Polarchivous\main.py", "--x"], "Polarchivous"),
    ("python.exe", ["python", "-X", "utf8", "-m", "screentime"], "Screentime"),
    ("python.exe", ["python", "-m", "mytool.__main__"], "Mytool"),
    ("python.exe", ["python"], None),
    ("python.exe", ["python", "-c", "print(1)"], None),
    ("javaw.exe", ["javaw", "-Xmx2G", "-jar", "C:/g/Minecraft.jar"], "Minecraft"),
    ("java.exe", ["java", "-cp", "lib/*", "com.acme.CoolApp"], "CoolApp"),
    ("node.exe", ["node", "--inspect", "server.js"], "Server"),
    ("node.exe", ["node", "C:/proj/bot/index.js"], "Bot"),
    ("pythonw.exe", ["pythonw", r"C:\x\Bo3_Remap\tray.pyw"], "Bo3_Remap"),
])
def test_script_name(exe, cmd, expected):
    assert script_name(exe, cmd) == expected


def test_generic_module_uses_cwd():
    assert script_name("pythonw.exe", ["pythonw", "-X", "utf8", "-m", "app"], r"C:\c\MPVScanner") == "MPVScanner"


def test_friendly_name_script_marker():
    assert friendly_name("python.exe", "script:Polarchivous") == "Polarchivous"


def test_friendly_name_fallback_stem():
    assert friendly_name("zzunknown.exe", "") == "Zzunknown"
