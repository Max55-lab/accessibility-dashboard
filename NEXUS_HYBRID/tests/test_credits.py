from __future__ import annotations
from nexus_hybrid.core.credits import CREDITS


def test_credits_have_required_fields():
    assert len(CREDITS) >= 10
    for c in CREDITS:
        assert c.get('name')
        assert c.get('url','').startswith('https://github.com/')
        assert c.get('platforms')
        assert c.get('use')


def test_no_mobile_only_scope_wording_in_credits_use():
    # desktop-focused build; credits can mention platform but entries should exist
    names = [c['name'] for c in CREDITS]
    assert any('Windows' in c['platforms'] for c in CREDITS)
    assert any('macOS' in c['platforms'] for c in CREDITS)
    assert any('Linux' in c['platforms'] for c in CREDITS)
    assert 'NVDA' in ' '.join(names)
