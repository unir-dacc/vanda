"""
Avaliação do modelo treinado no split de teste (held-out).

Reporta precision/recall/F1 por classe e matriz de confusão em três recortes:
  1. test completo
  2. test sem exemplos aumentados (source *_aug)
  3. test sem aumentados e sem PMIDs presentes no treino (livre de vazamento)

Uso:
    python training/evaluate.py --data ./training/training_data.json --model ./training/model
"""

import argparse
import json
import logging

import torch
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from transformers import AutoModelForSequenceClassification, AutoTokenizer

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

LABEL2ID = {"beneficial": 0, "harmful": 1, "neutral": 2, "no_relation": 3}
LABELS = list(LABEL2ID.keys())


def predict(examples, model, tokenizer, device, batch_size):
	preds = []
	model.eval()
	with torch.no_grad():
		for i in range(0, len(examples), batch_size):
			texts = [ex["text"] for ex in examples[i : i + batch_size]]
			enc = tokenizer(texts, max_length=256, padding=True, truncation=True, return_tensors="pt").to(device)
			preds.extend(model(**enc).logits.argmax(dim=-1).cpu().tolist())
	return preds


def report(name, examples, preds):
	if not examples:
		logger.info(f"\n=== {name}: vazio")
		return
	y_true = [LABEL2ID[ex["direction"]] for ex in examples]
	logger.info(f"\n=== {name} (n={len(examples)})")
	logger.info(f"F1-macro: {f1_score(y_true, preds, average='macro'):.4f}")
	logger.info("\n" + classification_report(y_true, preds, labels=range(len(LABELS)), target_names=LABELS, digits=4, zero_division=0))
	cm = confusion_matrix(y_true, preds, labels=range(len(LABELS)))
	logger.info("Matriz de confusão (linhas = verdadeiro, colunas = predito)")
	logger.info(f"{'':>12} " + " ".join(f"{l[:11]:>11}" for l in LABELS))
	for label, row in zip(LABELS, cm):
		logger.info(f"{label:>12} " + " ".join(f"{v:>11}" for v in row))


def main(args):
	with open(args.data) as f:
		data = json.load(f)
	test = data["test"]
	train_pmids = {str(ex.get("pmid")) for ex in data["train"] if ex.get("pmid")}

	device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
	tokenizer = AutoTokenizer.from_pretrained(args.model)
	model = AutoModelForSequenceClassification.from_pretrained(args.model).to(device)

	preds = predict(test, model, tokenizer, device, args.batch_size)

	subsets = {
		"Test completo": lambda ex: True,
		"Test sem aumentados": lambda ex: not ex.get("source", "").endswith("_aug"),
		"Test sem aumentados e sem PMID do treino": lambda ex: not ex.get("source", "").endswith("_aug")
		and str(ex.get("pmid")) not in train_pmids,
	}
	for name, keep in subsets.items():
		idx = [i for i, ex in enumerate(test) if keep(ex)]
		report(name, [test[i] for i in idx], [preds[i] for i in idx])


if __name__ == "__main__":
	parser = argparse.ArgumentParser()
	parser.add_argument("--data", default="./training/training_data.json")
	parser.add_argument("--model", default="./training/model")
	parser.add_argument("--batch_size", type=int, default=64)
	main(parser.parse_args())
