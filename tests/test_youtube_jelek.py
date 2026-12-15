from kozgaz_fm.youtube import felirat_szoveg, jelek_infobol


def test_kategoria_szerint():
    assert jelek_infobol({"categories": ["Comedy"]}).nem_zene
    assert not jelek_infobol({"categories": ["Music"]}).nem_zene
    j = jelek_infobol({"categories": ["Entertainment"]})
    assert not j.nem_zene and j.ketes


def test_allo_video_short():
    assert jelek_infobol({"categories": ["Music"], "width": 1080, "height": 1920}).nem_zene
    assert jelek_infobol({"categories": ["Music"], "original_url": "https://youtube.com/shorts/x"}).nem_zene


def test_felirat_url_es_szoveg():
    info = {"automatic_captions": {"en": [{"ext": "json3", "url": "en"}], "hu-orig": [{"ext": "vtt", "url": "v"},
                                                                                     {"ext": "json3", "url": "hu"}]}}
    assert jelek_infobol(info).felirat_url == "hu"
    assert felirat_szoveg({"events": [{"segs": [{"utf8": "a"}, {"utf8": "b"}]}, {}]}) == "a b"
