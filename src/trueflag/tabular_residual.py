"""The single authorized small CPU tabular residual-network candidate."""
import numpy as np
import torch
from torch import nn
from sklearn.base import BaseEstimator, ClassifierMixin


class ResidualBlock(nn.Module):
    def __init__(self, width=64, dropout=.1):
        super().__init__()
        self.branch=nn.Sequential(nn.LayerNorm(width),nn.Linear(width,width),nn.ReLU(),nn.Dropout(dropout),nn.Linear(width,width),nn.Dropout(dropout))

    def forward(self,x):
        return x+self.branch(x)


class SmallResidualNetwork(nn.Module):
    def __init__(self,input_dim,width=64,blocks=2,dropout=.1):
        super().__init__()
        self.input=nn.Linear(input_dim,width)
        self.blocks=nn.Sequential(*[ResidualBlock(width,dropout) for _ in range(blocks)])
        self.head=nn.Sequential(nn.LayerNorm(width),nn.ReLU(),nn.Linear(width,1))

    def forward(self,x):
        return self.head(self.blocks(self.input(x))).flatten()


class TabularResidualClassifier(ClassifierMixin,BaseEstimator):
    """Probability interface with CPU-array state serialization and fixed epochs.

    The external experiment chooses epochs using only its saved inner split.
    Each fit starts fresh; partial_fit advances batches, dropout and AdamW state.
    """
    def __init__(self,seed=20261004,width=64,blocks=2,dropout=.1,learning_rate=.001,weight_decay=.01,batch_size=128,epochs=1):
        self.seed=seed;self.width=width;self.blocks=blocks;self.dropout=dropout
        self.learning_rate=learning_rate;self.weight_decay=weight_decay;self.batch_size=batch_size;self.epochs=epochs

    def initialize(self,input_dim):
        torch.set_num_threads(1);torch.use_deterministic_algorithms(True);torch.manual_seed(self.seed)
        self.network_=SmallResidualNetwork(input_dim,self.width,self.blocks,self.dropout).cpu().float()
        self.optimizer_=torch.optim.AdamW(self.network_.parameters(),lr=self.learning_rate,weight_decay=self.weight_decay)
        self.batch_generator_=torch.Generator(device='cpu').manual_seed(self.seed)
        self.classes_=np.array([0,1]);self.n_features_in_=input_dim;self.epochs_trained_=0
        return self

    def partial_fit(self,X,y,classes=None):
        x=torch.as_tensor(np.asarray(X,dtype=np.float32));target=torch.as_tensor(np.asarray(y,dtype=np.float32)).flatten()
        if not hasattr(self,'network_'):self.initialize(x.shape[1])
        self.network_.train();order=torch.randperm(len(x),generator=self.batch_generator_)
        criterion=nn.BCEWithLogitsLoss(reduction='mean')
        for start in range(0,len(x),self.batch_size):
            index=order[start:start+self.batch_size];self.optimizer_.zero_grad(set_to_none=True)
            loss=criterion(self.network_(x[index]),target[index]);loss.backward();self.optimizer_.step()
            if not torch.isfinite(loss):raise FloatingPointError('Nonfinite residual-network training loss')
        self.epochs_trained_+=1
        return self

    def fit(self,X,y):
        self.initialize(np.asarray(X).shape[1])
        for _ in range(self.epochs):self.partial_fit(X,y)
        return self

    def validation_log_loss(self,X,y):
        self.network_.eval()
        with torch.inference_mode():
            logits=self.network_(torch.as_tensor(np.asarray(X,dtype=np.float32)))
            loss=nn.functional.binary_cross_entropy_with_logits(logits,torch.as_tensor(np.asarray(y,dtype=np.float32)).flatten(),reduction='mean')
        return float(loss)

    def predict_proba(self,X):
        self.network_.eval()
        with torch.inference_mode():
            positive=torch.sigmoid(self.network_(torch.as_tensor(np.asarray(X,dtype=np.float32)))).numpy().astype(np.float64)
        return np.column_stack([1-positive,positive])

    def __getstate__(self):
        state=self.__dict__.copy()
        if 'network_' in state:
            state['network_arrays_']={k:v.detach().cpu().numpy().copy() for k,v in state.pop('network_').state_dict().items()}
        state.pop('optimizer_',None);state.pop('batch_generator_',None)
        return state

    def __setstate__(self,state):
        arrays=state.pop('network_arrays_',None);self.__dict__.update(state)
        if arrays is not None:
            # Restoration is inference-only and does not disturb training RNG state.
            with torch.random.fork_rng(devices=[]):self.network_=SmallResidualNetwork(self.n_features_in_,self.width,self.blocks,self.dropout).cpu().float()
            self.network_.load_state_dict({k:torch.from_numpy(v) for k,v in arrays.items()});self.network_.eval()


class AveragedScorer(ClassifierMixin,BaseEstimator):
    """Frozen equal-weight probability average of complete fitted pipelines."""
    def __init__(self,members):
        self.members=members;self.classes_=np.array([0,1])

    def fit(self,X,y):
        raise RuntimeError('Fit the three authorized members separately; ensemble weights are fixed.')

    def predict_proba(self,X):
        return np.mean(np.stack([p.predict_proba(X) for p in self.members]),axis=0)
