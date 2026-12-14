import numpy as np
import matplotlib.pyplot as plt
def make_figure():
    x = np.linspace(0, 10, 200)
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot(x, np.sin(x), lw=0.3, label="sin")
    ax.fill_between(x, np.sin(x) - 0.2, np.sin(x) + 0.2, alpha=0.3)
    ax.scatter(x[::20], np.cos(x[::20]), s=10, alpha=0.5)
    ax.set_xlabel("Time (s)"); ax.set_ylabel("Amplitude (μV)"); ax.set_title("Signal ± 1σ band"); ax.legend()
    return fig
