"""Demo TF-IDF urgency classifier.

The included examples are hand-authored demonstration labels. They are not a
representative civic dataset and do not establish accuracy or suitability for
real dispatch. Keep human review in the workflow.
"""
import re
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

MODEL_VERSION = 'civicconnect-demo-tfidf-v1'
TRAINING_EXAMPLES = [
    ('live wire sparking fallen electric cable danger', 'Critical'),
    ('person injured road crash immediate danger', 'Critical'),
    ('open manhole child fell serious hazard', 'Critical'),
    ('streetlight broken dark neighborhood', 'High'),
    ('garbage not collected for days foul smell', 'Moderate'),
    ('water pipe burst flooding homes', 'High'),
    ('small pothole on quiet lane', 'Low'),
    ('road surface damaged and needs repair', 'Moderate'),
    ('drain blocked overflowing sewage', 'High'),
    ('waste dumped near river pollution', 'High'),
    ('minor paint peeling public bench', 'Low'),
    ('broken traffic signal busy intersection near school', 'High'),
    ('smoke from fire threatening nearby homes', 'Critical'),
    ('water unavailable across neighborhood for days', 'High'),
    ('fallen tree blocking road after storm', 'High'),
    ('small litter pile beside public bin', 'Low'),
]
MODEL = Pipeline([
    ('tfidf', TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
    ('clf', LogisticRegression(max_iter=600, class_weight='balanced', random_state=17)),
]).fit([row[0] for row in TRAINING_EXAMPLES], [row[1] for row in TRAINING_EXAMPLES])
SAFETY_SIGNALS = re.compile(
    r'\b(live wire|sparking|injur\w*|fire|collapse|fell|electroc\w*|gas leak|open manhole|'
    r'life.?threatening|trapped|unconscious|explosion)\b', re.I
)


def classify_urgency(title, description, category, location='', safety_impact=False):
    """Return a label plus demo-model metadata; never represents validated accuracy."""
    context = ' '.join(str(part or '') for part in
                       (title, description, category, location, 'public safety impact' if safety_impact else ''))
    probabilities = MODEL.predict_proba([context])[0]
    classes = MODEL.named_steps['clf'].classes_
    best = int(probabilities.argmax())
    label = str(classes[best])
    confidence = float(probabilities[best])
    signal = bool(SAFETY_SIGNALS.search(context))
    if signal or safety_impact:
        label = 'Critical'
        confidence = max(confidence, 0.75)
    return {'label': label, 'confidence': round(confidence, 3), 'model_version': MODEL_VERSION,
            'training_examples': len(TRAINING_EXAMPLES), 'safety_signal': signal or bool(safety_impact)}


def predict_urgency(title, description, category, location='', safety_impact=False):
    """Compatibility helper returning only the urgency label."""
    return classify_urgency(title, description, category, location, safety_impact)['label']
