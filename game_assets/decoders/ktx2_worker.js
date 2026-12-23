// Runs the KTX2 decoder, which makes functions out of text. The page forbids that; this worker is served with a rule of its own that allows it
// and nothing else: no network, no page. Its first message is the decoder, see tools/look/look.js.
onmessage = ({ data }) => { onmessage = null; (0, eval)(data); };
