class BertReranker:
    def __init__(self, model_name="distilbert-base-uncased"):
        self.enabled = False
        try:
            import torch
            from transformers import DistilBertForMaskedLM, DistilBertTokenizer

            print(
                f"BertReranker: Loading model '{model_name}'... "
                "(this may take time on first run)"
            )
            self.tokenizer = DistilBertTokenizer.from_pretrained(model_name)
            self.model = DistilBertForMaskedLM.from_pretrained(model_name)
            self.model.eval()
            self.torch = torch
            self.enabled = True
            print("BertReranker: Model loaded successfully.")
        except Exception as e:
            print(f"BertReranker: Error loading model: {e}")
            print("BertReranker: Running in disabled mode.")

    def score_sentence(self, sentence):
        if not self.enabled:
            return 0.0

        # Tokenize and compute loss as a proxy for sentence quality
        tok = self.tokenizer.tokenize(sentence)
        ids = self.tokenizer.convert_tokens_to_ids(tok)
        tensor_input = self.torch.tensor([ids])

        with self.torch.no_grad():
            outputs = self.model(tensor_input, labels=tensor_input)
            loss = outputs[0]

        return -float(loss.item())

    def rank_candidates(self, context_sentence, target_word, candidates):
        if not self.enabled:
            # Return candidates unchanged but prefer original order
            return candidates

        scored_candidates = []
        for cand in candidates:
            sent = context_sentence.replace("*", cand)
            score = self.score_sentence(sent)
            scored_candidates.append((cand, score))

        scored_candidates.sort(key=lambda x: x[1], reverse=True)
        return [x[0] for x in scored_candidates]


if __name__ == "__main__":
    reranker = BertReranker()
    if reranker.enabled:
        context = "The * of liberty."
        candidates = ["statue", "state", "status"]
        print(f"Context: {context}")
        ranked = reranker.rank_candidates(context, "*", candidates)
        print(f"Ranked: {ranked}")
