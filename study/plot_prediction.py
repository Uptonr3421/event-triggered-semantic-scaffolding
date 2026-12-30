"""Plot the existing exact propagation prediction. Requires matplotlib."""
from fractions import Fraction as F
from pathlib import Path
from study.diamond import predict
import matplotlib.pyplot as plt

out=Path(__file__).parent/'isolated-pilot'
out.mkdir(exist_ok=True)
xs=[F(i,100) for i in range(101)]
fig,axes=plt.subplots(1,2,figsize=(11,5.8),layout='constrained')
fig.patch.set_facecolor('#f8f8f2')
for placement,label,color,style in [('source','Correction at source','#215349','-'),('join','Correction at join','#df6c36','--')]:
    values=[predict(F(2,5),F(3,4),s,placement) for s in xs]
    for i,ax in enumerate(axes):
        ax.set_facecolor('#f8f8f2')
        ax.plot([float(s)*100 for s in xs],[float(v[i]) for v in values],label=label,color=color,linestyle=style,linewidth=2.5)
for ax in axes:
    ax.set_xlabel('Correction success probability (%)')
    ax.set_xlim(0,100);ax.set_ylim(bottom=0);ax.grid(alpha=.2)
    for s in ('top','right'):ax.spines[s].set_visible(False)
axes[0].set_ylabel('Expected affected outputs (of 5)')
axes[0].set_title('Earlier correction limits upstream burden')
axes[1].set_ylabel('Probability of terminal error')
axes[1].set_title('The terminal error curves coincide')
axes[1].legend(frameon=False,fontsize=9)
fig.suptitle('Alignment AI Research Division\nWhat the analytical model predicts',x=.02,ha='left',fontweight='bold',fontsize=16,color='#163e36')
fig.text(.02,-.055,'Synthetic prediction, not measured agent performance. Initial error p = 0.4; transmission q = 0.75; no bypass.\nBoth placements have equal correction efficacy. Assumes the five-output independent-edge model in study/diamond.py.',fontsize=9,color='#344d47')
for suffix in ('png','svg'):fig.savefig(out/f'prediction.{suffix}',dpi=180,bbox_inches='tight',facecolor=fig.get_facecolor())
