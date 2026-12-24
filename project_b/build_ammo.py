"""Keep the retired promotion URL on the strict acoustic policy page."""
from release_guard import ROOT, policy, legacy


def main():
    policy()
    path = ROOT / 'ammo.html'
    original = legacy.PAGES
    try:
        legacy.PAGES = ['ammo.html']
        legacy.main()
    finally:
        legacy.PAGES = original
    if path.read_text(encoding='utf8') != legacy.STUB.format():
        raise SystemExit('Missing strict redirect for ammo.html')


if __name__ == '__main__':
    main()
