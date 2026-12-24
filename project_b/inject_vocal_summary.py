"""Keep the retired vocal page quarantined, even during intermediate builds."""
from release_guard import ROOT, policy, legacy

if __name__ == "__main__":
    statement = policy()
    legacy.PAGES = ["vocal.html"]
    legacy.main()
    if (ROOT/"vocal.html").read_text(encoding="utf8") != legacy.STUB.format():
        raise ValueError("vocal.html")
    print("vocal.html → acoustic-v1.html", statement)
