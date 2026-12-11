from gemini_cast_tts import payload, cast_range


def test_moods_reach_provider_metadata_without_changing_spoken_words():
    text = "That changes my view."
    for speaker, voice in [('JAMIE', 'Sulafat'), ('RUFUS', 'Iapetus')]:
        styles = set()
        for mood in ('delight', 'pushback', 'concern', 'concession', 'disbelief'):
            result = payload(text, speaker, mood, voice, 'Respond to your colleague.')
            part = result['contents'][0]['parts'][0]
            assert part['text'] == text
            assert cast_range(speaker, mood) in part['speech_metadata']['style']
            assert result['generationConfig']['speechConfig']['voiceConfig']['voice'] == voice
            styles.add(part['speech_metadata']['style'])
        assert len(styles) == 5


def test_sponsor_does_not_receive_dramatic_mood_overlay():
    result = payload("The Ledger is our sponsor.", 'RUFUS', 'disbelief', 'Iapetus', 'Dramatic note')
    style = result['contents'][0]['parts'][0]['speech_metadata']['style']
    assert 'Sincere, clear sponsor read' in style
    assert 'Dramatic note' not in style
    assert cast_range('RUFUS', 'disbelief') not in style
