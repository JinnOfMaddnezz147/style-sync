"""
Module 8: machine-learning step with scikit-learn.

TF-IDF turns each salon service (name + keywords + description) into a vector, and cosine
similarity scores how closely a recommendation's text matches each service. The best score
wins, so the planner picks the most relevant service rather than just any keyword hit.
If scikit-learn is missing, everything falls back to plain keyword matching.
"""
try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError:  # pragma: no cover
    TfidfVectorizer = None


def available():
    return TfidfVectorizer is not None


def service_text(service):
    return f"{service.name} {service.name} {service.keywords.replace(',', ' ')} {service.description}"


class ServiceRanker:
    """Fit once per plan, then rank services for each recommendation text."""

    def __init__(self, services):
        self.services = list(services)
        self._vec = None
        if TfidfVectorizer is None or not self.services:
            return
        try:
            self._vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
            self._matrix = self._vec.fit_transform([service_text(s) for s in self.services])
        except ValueError:  # empty vocabulary
            self._vec = None

    def rank(self, query):
        """Return [(service, score 0..1)] best first. Scores are 0 when scikit-learn is unavailable."""
        if self._vec is None:
            return [(s, 0.0) for s in self.services]
        scores = cosine_similarity(self._vec.transform([query]), self._matrix).ravel()
        return sorted(zip(self.services, (float(x) for x in scores)), key=lambda t: (-t[1], t[0].price))
