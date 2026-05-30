import opendssdirect as dss
from pathlib import Path
m = Path("ref/UDICO Hosting Capacity Analysis/opendss/22kVPowerNetwork/TuyHaStation3T/477/Master.dss")
dss.Text.Command("Clear"); dss.Text.Command(f'Redirect "{m}"'); dss.Text.Command("Solve")
print("BUSES:")
for b in dss.Circuit.AllBusNames():
    dss.Circuit.SetActiveBus(b)
    print(f"  {b:20s} kVbase={dss.Bus.kVBase():.4f} nodes={dss.Bus.Nodes()} vpu={dss.Bus.puVmagAngle()[::2]}")
print("\nLINES:")
n=dss.Lines.First()
while n>0:
    print(f"  {dss.Lines.Name():20s} b1={dss.Lines.Bus1()} b2={dss.Lines.Bus2()} R1={dss.Lines.R1()} X1={dss.Lines.X1()} C1={dss.Lines.C1()} len={dss.Lines.Length()} units={dss.Lines.Units()} norm={dss.CktElement.NormalAmps()}")
    n=dss.Lines.Next()
print("\nTRANSFORMERS:")
n=dss.Transformers.First()
while n>0:
    name=dss.Transformers.Name()
    dss.Circuit.SetActiveElement(f"Transformer.{name}")
    print(f"  {name:18s} kva={dss.Transformers.kVA()} xhl={dss.Transformers.Xhl()} R={dss.Transformers.R()} buses={dss.Properties.Value('buses')} kvs={dss.Properties.Value('kVs')} conns={dss.Properties.Value('conns')}")
    n=dss.Transformers.Next()
print("\nLOADS:")
n=dss.Loads.First()
while n>0:
    print(f"  {dss.Loads.Name():16s} kW={dss.Loads.kW()} kvar={dss.Loads.kvar()} kv={dss.Loads.kV()} bus={dss.Properties.Value('bus1')}")
    n=dss.Loads.Next()
print("\nVSOURCE:", dss.Vsources.AllNames(), "basekv", dss.Vsources.BasekV(), "pu", dss.Vsources.PU())
