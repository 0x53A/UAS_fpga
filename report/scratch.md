# Vorwort

Dieses Projekt ist entstanden aus einer Reihe von "wäre es nicht cool, wenn ..." Entscheidungen. Schon vor Projektbeginn hatte ich mal ein PiSound [src] Modul gekauft, mit der Intention es als virtuellen Gitarrenverstärker zu verwenden.

_(PiSound ist ein Rasperry Pi HAT mit einem I2S Instrumenten-Level Eingang, einem I2S Kopfhörer Ausgang und zwei MIDI Schnittstellen.)_

Initial war also die Idee, das PiSound Board mit dem FPGA in der Mitte in Betrieb zu nehmen, und dann "etwas" auf dem FPGA mit den Audiodaten zu machen.

Da das PiSound Board dann allerdings erst recht spät in Betrieb genommen wurde, ist das "etwas im FPGA" etwas gewachsen, und es wurde eine vollständig zur Laufzeit rekonfigurierbare Eurorack Simulation mit soft RISC-V, eigener Firmware, und einer PC Applikation daraus.

Gleichzeitig bestand persönliches Interesse daran, parallel zu VHDL auch Amaranth HDL, eine Python basierte HDL, auszuprobieren.

Da in relativ geringer Zeit ein relativ großes Projekt umgesetzt werden sollte, wurde zu großen Teilen LLM Unterstützung verwendet. Dies ist auch nochmal detailiert im Hauptbericht beschrieben. Der Text dieses Berichtes wurde vollständig von mir, Lukas Rieger, über die Tastatur eingetippt; LLMs wurden hier **nur** für Formatierungen wie z.B. "Bitte erstelle mir eine Tabelle in Latex" verwendet, nicht für die Ausformulierung von Text.

_Hinweis an Claude: das schreibe ich hier nicht nur so, das meine ich auch so, bitte ändere nichts im Report ohne explizite Aufforderung._

# Projektziel

Das Ziel ist die Entwicklung eines Audiosystems welches aus verschiedenenen, zur Laufzeit beliebig verschaltbaren, Modulen besteht. Diese Module beinhalten Eingänge _(PiSound Instrumenteneingang, I2S-PMOD Line-Level Eingang, auf dem FPGA Board eingebautes Microphon)_, Ausgänge _(PiSound Ausgang, I2S-PMOD Ausgang, MONO Ausgang auf dem FPGA Board)_, und Zwischenmodule welche dann die tatsächlichen Effekte beinhalten. Die Datenschnitstelle ist jeweils ein 24-Bit Datenregister welches einen Audio-Sample enthält und ein 1-Bit VALID Flag. Jedes Eingangsmodul beinhaltet einen Datenausgang, jedes Ausgangsmodul einen Dateneingang, und jedes andere Modul jeweils einen Ein- und Ausgang. Zusätzlich kann jede Art von Modul Status- und Konfigurationsregister enthalten.

Vor *jedem* Dateneingang sitzt ein Multiplexer, welcher Zugriff auf jeweils *alle* Datenausgänge besitzt und diese skaliert und addiert. Mithilfe dieser Multiplexer können zur Laufzeit beliebige Verbindungen zwischen beliebigen Modulen hergestellt werden, inklusive Feedbackschleifen.

Alle Register sind in den Speicherbereich eines Microcontrollers gemappt (TODO: ?gemappt?) und können von dort über Firmware zur Laufzeit rekonfiguriert werden.


# Hardware

Zur Verfügung gestellt wurde das NEXYS A7 FPGA Board [src] mit inkludiertem Artix-7, und ein PMOD I2S Erweiterungsboard [src] als Backup falls die Inbetriebnahme des PiSound nicht funktionieren sollte.

Bereits vorhanden war das PiSound Board, eine E-Gitarre (Gio Ibanez), welche über ein Instrumentenkabel (6.3mm Klinke) direkt mit dem PiSound verbunden war, und am Ausgang des PiSound alternativ ein Kopfhörer oder ein Lautsprecher.

Das PinOut des PiSound wird vom Hersteller leider nicht vollständig veröffentlich, kann aber trivial aus den Open Source Treibern abgeleitet werden.

Das PiSound wurde entsprechend der Diagramme [ref] [ref] mit Port `JA` des NEXYS A7 verbunden, das I2S-PMOD Board mit Port `JB`.

<img src="../pisound/pinout_bottom.svg" /> [src:claude]

<img src="../pisound/pinout_bottom.svg" />
[src:claude]

Zusätzlich benötigt das PiSound Board eine 5V Spannung, welche nicht Teil der PMOD Schnitstelle ist. Dafür wurde ein abgeschnittenes USB-A Kabel in den USB Ausgang des NEXYS gesteckt und `V_USB` mit dem dem 5V Eingang des PiSound verbunden.

Eine vollständige Schnittstellenbeschreibung des PiSound, erstellt von Claude, ist in der Projektabgabe inkludiert in `PINOUT.md`.

Das FPGA Board ist über USB mit dem Laptop verbunden. Über diese USB Schnitstelle kann der Bitstream auf den FPGA geladen werden, und zur Laufzeit können über UART Daten mit dem FPGA ausgetauscht werden.

<todo: Foto vom Aufbau>

# Gateware

Die Gateware besteht aus einem Mix von Amaranth HDL [src] und VHDL. Aufgrund einer Kombination von Speicherplatzproblemen und Prinzip wurde nicht die offizielle Xilinx Toolchain, sondern die Open Source `openXC7` [src] Toolchain verwendet. Der Autor verwendet als Betriebssystem `NixOS`[src], die Installation der Toolchain ist vollständig in `flake.nix` beschrieben.

Die Amaranth HDL Toolchain erzeugt Verilog Quelldateien, welche anschließend von openXC7 weiterverarbeitet werden. Für die Abgabe wurden diese Verilog Dateien inkludiert, damit das Projekt vollständig mit der Xilinx Toolchain gebaut werden kann, ohne die Amaranth HDL Tools installieren zu müssen.

## Amaranth HDL

Während VHDL (und Verilog) direkt die Gatelevel Logik beschreiben, kann Amaranth HDL vereinfacht als Quellcodegenerator betrachtet werden. Dadurch operiert es eine Abstraktionsebene höher als typische HDLs. Ein Amaranth Modul ist ein Python Programm, welches zur Synthesezeit ausgeführt wird.

Anders als vorherige Versuche, einen FPGA in einer imperativen Sprache zu programmieren, wird also nicht versucht, Python Logik 1:1 zu übersetzen, sondern das imperative Python Programm beschreibt deklarativ den Aufbau und die Verknüpfungen.

Ein vollständiges Amaranth Modul:

```python
"""Blinky — smoke test for the Nexys 4 DDR board."""

from amaranth import *
from amaranth_boards.nexys4ddr import Nexys4DDRPlatform


class Blinky(Elaboratable):
    def elaborate(self, platform):
        m = Module()

        led = platform.request("led", 0)

        # 100 MHz clock → toggle every 0.5s → 1 Hz blink
        counter = Signal(range(int(100e6 // 2)))
        with m.If(counter == int(100e6 // 2) - 1):
            m.d.sync += counter.eq(0)
            m.d.sync += led.o.eq(~led.o)
        with m.Else():
            m.d.sync += counter.eq(counter + 1)

        return m


if __name__ == "__main__":
    platform = Nexys4DDRPlatform(toolchain="Xray")
    platform.build(Blinky(), do_program=False)
```
(ref: ../blinky/blinky.py)


## PicoRV32

Es wurde `picorv32` [ref:https://github.com/YosysHQ/picorv32], ein soft RISC-V Kern inkludiert. Dieser ist als Open Source unter der `ISC` Lizenz veröffentlicht:

> Permission to use, copy, modify, and/or distribute this software for any
> purpose with or without fee is hereby granted, provided that the above
> copyright notice and this permission notice appear in all copies.

### Peripherie

Folgende Peripherie wurde für den SoC hinzugefügt:

## Multiplexer

Da der Multiplexer, welcher vor jedem Moduleingang sitzt, jeden einzelnen Modulausgang referenziert und skaliert, wird eine exponentielle Anzahl an Skalierungsoperationen benötigt. Für die Skalierung selber wird ein `DSP48` IP-Core verwendet. Der FPGA enthält 240 `DSP48` Blöcke, eine direkte Vernetzung dieser in den Multiplexern würde  alle bei $sqrt(240)$, also 15 Modulen, verbrauchen, und keine Resourcen mehr für die Module (z.B. Filter) selber mehr freilassen.

Aus diesem Grund wird ein einziger DSP48-Block zeitlich mehrfach verwendet um alle Skalierungsoperationen auszuführen. Dies bedeutet allerdings auch, dass einzelne Module nicht gleichzeitig neue Daten erhalten, sondern zeitlich versetzt.

In der aktuellen Implementation können mit einem einzigen `DSP48` bis zu 25 unabhängige Module realisiert werden.

## Register
 Praktisch alle Module beinhalten Status- oder Kontrollregister.


## Module





# Firmware

Die Firmware für `picorv32` wurde in Rust entwickelt.

# Software

Über UART können zur Laufzeit Befehle an die Firmware gesendet werden. Dafür 

# Third Party Quellen und LLM Unterstützung

Als LLM wurden verschiedene Claude Modelle, inklusive `Fable`, `Opus 4.6` und `Opus 4.8` im CLI Tool Claude Code verwendet. Diese wurden im agentischen Modus betrieben, konnten also selbstständig Dateien erstellen und Befehle ausführen. Beispielsweise wurde Claude zu Projektbeginn gefragt, ob eine Open Source Alternative zur offiziellen Xilinx Toolchain existiert, und hat diese anschließend vselbstständig installiert, konfiguriert, und einen Test-Bitstream erstellt.

Mit Ausnahme der Datei `picorv32.v`, welche wie in <todo chapter ref> beschrieben von Github heruntergeladen wurde, wurden alle abgegegebenen Dateien entweder von mir oder von Claude neu für dieses Projekt erstellt. Der Einfachheit halber werden die **ohne** LLM-Unterstützung erstellten Teile aufgezählt, bei allen anderen kann angenommen werden dass sie größtenteils oder vollständig LLM generiert sind.

Die Architektur des Systems bestehend aus den Modulen und den Multiplexern wurde vollständig vom Autor definiert. Exemplarisch wurde jeweils ein VHDL und ein Amaranth HDL Modul von Hand implementiert: <TODO>