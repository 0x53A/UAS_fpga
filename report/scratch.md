# Motivation

Dieses Projekt ist entstanden aus einer Reihe von "wäre es nicht cool, wenn ..." Entscheidungen. Schon vor Projektbeginn hatte ich mal ein PiSound [src:https://blokas.io/pisound/] Modul gekauft, mit der Intention es als virtuellen Gitarrenverstärker zu verwenden.

_(PiSound ist ein Raspberry Pi HAT mit einem I2S Instrumenten-Level Eingang, einem I2S Kopfhörer Ausgang und zwei MIDI Schnittstellen.)_

Initial war also die Idee, das PiSound Board mit dem FPGA in der Mitte in Betrieb zu nehmen, und dann "etwas" auf dem FPGA mit den Audiodaten zu machen.

Da das PiSound Board dann allerdings erst recht spät in Betrieb genommen wurde, ist das "etwas im FPGA" etwas gewachsen, und es wurde eine vollständig zur Laufzeit rekonfigurierbare Eurorack Simulation mit soft RISC-V Kern und eigener Firmware daraus.

Gleichzeitig bestand persönliches Interesse daran, parallel zu VHDL auch Amaranth HDL, eine Python basierte HDL, auszuprobieren.

Da in relativ geringer Zeit ein relativ großes Projekt umgesetzt werden sollte, wurde zu großen Teilen LLM Unterstützung verwendet. Dies ist auch nochmal detailliert im Hauptbericht beschrieben. Der Text dieses Berichtes wurde vollständig von mir, Lukas Rieger, über die Tastatur eingetippt; LLMs wurden hier **nur** für Formatierungen wie z.B. "Bitte erstelle mir eine Tabelle in Latex" verwendet, nicht für die Ausformulierung von Text.


# Projektziel

Das Ziel ist die Entwicklung eines Audiosystems, welches aus verschiedenen, zur Laufzeit beliebig verschaltbaren Modulen besteht. Diese Module beinhalten Eingänge _(PiSound Instrumenteneingang, I2S-PMOD Line-Level Eingang, auf dem FPGA Board eingebautes Microphon)_, Ausgänge _(PiSound Ausgang, I2S-PMOD Ausgang, MONO Ausgang auf dem FPGA Board)_, und Zwischenmodule welche dann die tatsächlichen Effekte beinhalten. Die Datenschnittstelle ist jeweils ein 24-Bit Datenregister welches einen Audio-Sample enthält und ein 1-Bit VALID Flag. Jedes Eingangsmodul beinhaltet einen Datenausgang, jedes Ausgangsmodul einen Dateneingang, und jedes andere Modul jeweils einen Ein- und Ausgang. Zusätzlich kann jede Art von Modul Status- und Konfigurationsregister enthalten.

Vor *jedem* Dateneingang sitzt ein Multiplexer, welcher Zugriff auf jeweils *alle* Datenausgänge besitzt und diese skaliert und addiert. Mithilfe dieser Multiplexer können zur Laufzeit beliebige Verbindungen zwischen beliebigen Modulen hergestellt werden, inklusive Feedbackschleifen.

Alle Register sind in den Speicherbereich eines Mikrocontrollers gemappt und können von dort über Firmware zur Laufzeit rekonfiguriert werden.


# Hardware

Zur Verfügung gestellt wurde das NEXYS A7 FPGA Board [src:https://digilent.com/reference/programmable-logic/nexys-a7/start] mit inkludiertem Artix-7, und ein PMOD I2S Erweiterungsboard [src:https://digilent.com/reference/pmod/pmodi2s2/start] als Backup falls die Inbetriebnahme des PiSound nicht funktionieren sollte.

Bereits vorhanden war das PiSound Board, eine E-Gitarre (Gio Ibanez), welche über ein Instrumentenkabel (6.3mm Klinke) direkt mit dem PiSound verbunden war, und am Ausgang des PiSound alternativ ein Kopfhörer oder ein Lautsprecher.

Das PinOut des PiSound wird vom Hersteller leider nicht vollständig veröffentlich, kann aber trivial aus den Open Source Treibern abgeleitet werden.

Das PiSound wurde entsprechend der Diagramme [ref] [ref] mit Port `JA` des NEXYS A7 verbunden, das I2S-PMOD Board mit Port `JB`.

<img src="../pisound/pinout_bottom.svg" /> [src:claude]

<img src="../pisound/pinout_bottom.svg" />
[src:claude]

Zusätzlich benötigt das PiSound Board eine 5V Spannung, welche nicht Teil der PMOD Schnittstelle ist. Dafür wurde ein abgeschnittenes USB-A Kabel in den USB Ausgang des NEXYS gesteckt und `V_USB` mit dem dem 5V Eingang des PiSound verbunden.

Eine vollständige Schnittstellenbeschreibung des PiSound, erstellt von Claude, ist in der Projektabgabe inkludiert in `PINOUT.md`.

Das FPGA Board ist über USB mit dem Laptop verbunden. Über diese USB Schnittstelle kann der Bitstream auf den FPGA geladen werden, und zur Laufzeit können über UART Daten mit dem FPGA ausgetauscht werden.

<img src="aufbau.jpg">

# Gateware

Die Gateware besteht aus einem Mix von Amaranth HDL [src:https://amaranth-lang.org/docs/amaranth/v0.3/intro.html] und VHDL. Aufgrund einer Kombination von Speicherplatzproblemen und Prinzip wurde nicht die offizielle Xilinx Toolchain, sondern die Open Source `openXC7` [src:https://github.com/openxc7] Toolchain verwendet. Der Autor verwendet als Betriebssystem `NixOS`[src:https://www.cambridge.org/core/journals/journal-of-functional-programming/article/nixos-a-purely-functional-linux-distribution/C1ACBA2A51D2E5466820F5B5086EA2CE], die Installation der Toolchain ist vollständig in `flake.nix` beschrieben.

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

>ISC License
> 
>Copyright (C) 2015 - 2021  Claire Xenia Wolf <claire@yosyshq.com>
>
>Permission to use, copy, modify, and/or distribute this software for any
>purpose with or without fee is hereby granted, provided that the above
>copyright notice and this permission notice appear in all copies.
>
>THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
>WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
>MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
>ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
>WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
>ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
>OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

### Peripherie

Folgende Peripherie wurde für den SoC hinzugefügt:

 * ein 32-Bit Timer als Register, welche die Zeit in Millisekunden seit Boot enthält
 * die 5 Pushbuttons als Register
 * die 16 Switches als Register
 * die 16 LEDs als Register
 * die 8 7-Segment Displays, als Register welches eine Zahl von 0 bis 10 inklusive enthält. In HDL werden die entsprechenden Segmente aktiviert, die Form 0 bei Wert 10, ansonsten alle Segmente aus.
 * UART, implementiert als State Machine in HDL, mit einem Status Register und jeweils einem Byte Buffer für RX und TX


## Multiplexer

Da der Multiplexer, welcher vor jedem Moduleingang sitzt, jeden einzelnen Modulausgang referenziert und skaliert, wird eine quadratische Anzahl an Skalierungsoperationen benötigt. Für die Skalierung selber wird ein `DSP48` IP-Core verwendet. Der FPGA enthält 240 `DSP48` Blöcke, eine direkte Vernetzung dieser in den Multiplexern würde bei $sqrt(240)$, also 15 Modulen, alle vorhandenen Blöcke verbrauchen, und keine Ressourcen mehr für die Module (z.B. Filter) selber mehr freilassen.

Aus diesem Grund wird ein einziger DSP48-Block zeitlich mehrfach verwendet um alle Skalierungsoperationen auszuführen. Dies bedeutet allerdings auch, dass einzelne Module nicht gleichzeitig neue Daten erhalten, sondern zeitlich versetzt.

In der aktuellen Implementation können mit einem einzigen `DSP48` bis zu 25 unabhängige Module realisiert werden.



## Module

Zum aktuellen Zeitpunkt wurden folgende Module entwickelt:

| Modul | Typ | Beschreibung |
| --- | --- | --- |
| INSTR | Input | PiSound Instrumenteneingang |
| OSC | Input | Interner Sinus-Oszillator |
| SVF_M | Middle | State-Variable Lowpass Filter |
| ONEP | Middle | One-Pole Lowpass Filter |
| PASS | Middle | Passthrough ohne Signalveränderung |
| DIG | Middle | Digitale Verzerrung durch Entfernen von LSBs|
| CRN | Middle | Clipping Verzerrung |
| AMP | Middle | Verstärkung des Signals |
| OUT_L | Output | Linker PiSound DAC-Ausgang |
| OUT_R | Output | Rechter PiSound DAC-Ausgang |
| PWM | Output | PWM-Audioausgang auf dem FPGA Board |
| VD | Output | Lautstärkeerkennung |

# Firmware

Die Firmware für `picorv32` wurde in Rust entwickelt. Sie enthält ein interaktives Terminal, über welches die Koeffizienten (Verbindungen zwischen den Modulen) und Modulregister modifiziert werden können.

Wird das FPGA Board über USB an einen Computer angesteckt, stellt es zwei Serielle Schnittstellen bereit. Über die erste kann neue Gateware kopiert werden, über die zweite mit dem laufenden Programm kommuniziert werden. Unter Linux sind dies typischerweise `/dev/ttyUSB0` und `/dev/ttyUSB1`, die Zahl kann sich, abhängig davon welche USB Geräte noch verbunden sind, ändern.

Unter Linux kann dann über z.B. ``picocom -b 115200 /dev/ttyUSB1`` eine Verbindung geöffnet werden.

'?' zeigt eine Hilfe:

```
?
pisound console. Values decimal or 0x hex.
  c DST SRC GAIN   matrix coeff, Q2.16 (65536 = unity, 0 = disconnect)
  m MOD REG VAL    module register write
  z                zero all matrix coefficients
  d                restore default patch (dry instrument passthrough)
  ?                this help
```

Zusätzlich können vordefinierte Verbindungen über die Switches aktiviert werden.

Die Firmware wird vor Erstellen des Bitstreams kompiliert, und als ROM eingebettet.

# Third Party Quellen, LLM Unterstützung und Eigenleistung

Als LLM wurden verschiedene Claude Modelle, inklusive `Fable`, `Opus 4.6` und `Opus 4.8` im CLI Tool `Claude Code` verwendet. Diese wurden im agentischen Modus betrieben, konnten also selbstständig Dateien erstellen und Befehle ausführen. Beispielsweise wurde Claude zu Projektbeginn gefragt, ob eine Open Source Alternative zur offiziellen Xilinx Toolchain existiert, und hat diese anschließend selbstständig installiert, konfiguriert, und einen Test-Bitstream erstellt.

Mit Ausnahme der Datei `picorv32.v`, welche wie in <todo chapter ref> beschrieben von Github heruntergeladen wurde, wurden alle abgegegebenen Dateien entweder von mir oder von Claude neu für dieses Projekt erstellt. Der Einfachheit halber werden folgend die **ohne** LLM-Unterstützung erstellten Teile aufgezählt, bei allen anderen kann angenommen werden dass sie größtenteils oder vollständig LLM generiert sind.

Die Architektur des Systems, bestehend aus den Modulen und den Multiplexern, wurde vom Autor definiert.

Einfachere Module wie amplify, crunch, discretize wurden komplett selbstständig entwickelt. Bei dem Modul für die Lautstärkenerkennung wurde das LLM während der Entwicklung für die Beantwortung von Detailfragen verwendet, z.B. wie genau ein Ringbuffer in VHDL erstellt werden kann.

Die Lautstärkenerkennung selber wurde in VHDL entwickelt und in einer generierten VHDL Testbench simuliert.


# Rückblick, Probleme

Bei der Inbetriebnahme des PiSound Boards war das einzige größere Problem, dass das Board zwei Pins für die 3.3V Versorgungsspannung hat, welche aber intern nicht verbunden sind. Zuerst wurde nur einer davon angeschlossen. Nachdem dieses Problem entdeckt wurde, und beide Pins angeschlossen waren, haben die I2S Schnittstellen sofort funktioniert.

Eine positive Überraschung war die einfach Verbindung von VHDL, Verilog und Amaranth HDL Code.

Die komplizierteren LLM generierten Konstrukte wie z.B. `CfgBridge`, welches dafür zuständig ist, Registerzugriffe zwischen den beiden Taktdomänen zu ermöglichen, kann ich beim Lesen teilweise verstehen, bin aber weit davon weg solchen Code selbst zu erstellen.

# Ergebnis

Alle Teilfunktionalitäten funktionieren - der Gitarreneingang, der Lautsprecherausgang, die Beispielfilter, welche den Ton verändern, und die Rekonfiguration über die Switches oder USB zur Laufzeit.

Da der PiSound relativ schnell funktioniert hatte, wurde das PMOD Board noch nicht in Betrieb genommen.

# Ausblick, Nächste Schritte

Auch wenn nur kleine Teile vollständig von mir selbst entwickelt wurden, bin ich stolz auf den aktuellen Stand.  Als nächstes werde ich versuchen, ein günstiges FPGA Board privat zu besorgen, um das Projekt fortführen zu können. Dann können weitere Filter implementiert werden, und eventuell eine GUI für die einfachere Konfiguration.

