import csv, math, sys, collections
EX = {"q14a","q33","q56","q60","q71","q47","q57","q58","q75"}
def geo(x): return math.exp(sum(math.log(max(a,1e-3)) for a in x)/len(x))
for path in sys.argv[1:]:
    rows = list(csv.DictReader(open(path)))
    for ph in ("cold","warm","fuzz"):
        rr = [r for r in rows if r["phase"]==ph and r["q"] not in EX]
        c = [float(r["client_s"]) for r in rr]; s = [float(r["server_s"]) for r in rr if r["server_s"]]
        print(path.split("/")[-1], ph, "n", len(rr), "client geo %.3f sum %.1f | server geo %.3f sum %.1f" % (geo(c), sum(c), geo(s), sum(s)))
