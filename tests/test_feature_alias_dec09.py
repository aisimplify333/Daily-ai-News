from jamie_transformation import repeated_feature


def test_recent_everyday_feature_aliases_do_not_repeat():
    history = [{'dialogue': 'JAMIE: Be My AI describes a family photo.'},
               {'dialogue': 'JAMIE: Merlin Sound ID suggests possible birds.'}]
    assert repeated_feature({'tool': 'Cornell Merlin Sound ID', 'subject': 'A new nature walk'}, history)
    assert repeated_feature({'tool': 'Be My Eyes', 'subject': 'An accessible image'}, history)
    assert not repeated_feature({'tool': 'DuckDB', 'subject': 'Check synthetic orders'}, history)


def test_whatsapp_is_not_sap():
    history = [{'dialogue': 'SAP Joule handles an approval request.'}]
    assert not repeated_feature({'tool': 'WhatsApp Scam Alert', 'subject': 'Pausing before an unexpected parcel message'}, history)
    assert repeated_feature({'tool': 'SAP Joule', 'subject': 'Another approval'}, history)
