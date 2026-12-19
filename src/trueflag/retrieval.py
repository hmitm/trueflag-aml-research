"""Fixed sparse lexical retrievers; no reference labels enter fitting/ranking."""
import collections, re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS

def tokens(s):
    return [x for x in re.findall(r'[a-z0-9]+',s.lower()) if x not in ENGLISH_STOP_WORDS]

def top(scores,k):
    # Stable corpus-order tie breaking, including zero scores.
    return sorted(range(len(scores)),key=lambda i:(-float(scores[i]),i))[:k]

class Tfidf:
    def __init__(self,texts):
        self.vectorizer=TfidfVectorizer(stop_words='english',ngram_range=(1,2),sublinear_tf=True)
        self.matrix=self.vectorizer.fit_transform(texts)
    def query(self,text,k=5):
        s=(self.matrix @ self.vectorizer.transform([text]).T).toarray().ravel()
        return [(i,float(s[i])) for i in top(s,k)]

class BM25:
    def __init__(self,texts,k1=1.5,b=.75):
        self.k1,self.b=k1,b; self.n=len(texts)
        counts=[collections.Counter(tokens(x)) for x in texts]
        lens=np.array([sum(x.values()) for x in counts],dtype=float)
        avg=float(lens.mean()) or 1.
        postings=collections.defaultdict(list)
        for i,c in enumerate(counts):
            for t,f in c.items():postings[t].append((i,f))
        self.weights={}
        for t,p in postings.items():
            idx=np.array([x[0] for x in p],dtype=np.int32); f=np.array([x[1] for x in p],dtype=float)
            idf=np.log(1+(self.n-len(p)+.5)/(len(p)+.5))
            self.weights[t]=(idx,idf*f*(k1+1)/(f+k1*(1-b+b*lens[idx]/avg)))
    def query(self,text,k=5):
        s=np.zeros(self.n)
        for t,count in collections.Counter(tokens(text)).items():
            if t in self.weights:
                ix,v=self.weights[t];s[ix]+=v*count
        return [(i,float(s[i])) for i in top(s,k)]

def measures(ids,alternatives):
    sets=[set(s) for s in alternatives]; union=set().union(*sets)
    return {**{f'hit{k}':int(bool(set(ids[:k])&union)) for k in (1,3,5)},
            'recall5':max(len(set(ids[:5])&s)/len(s) for s in sets),
            'complete5':int(any(s<=set(ids[:5]) for s in sets))}
