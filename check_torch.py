import torch
print("=== PyTorch Information ===")
print(f"PyTorch version: {torch.__version__}")
print(f"CUDA available: {torch.cuda.is_available()}")
print(f"All attributes of torch: {[attr for attr in dir(torch) if not attr.startswith('_')]}")
print(f"Has classes attribute: {hasattr(torch, 'classes')}")
if hasattr(torch, 'classes'):
    print(f"Classes attributes: {[attr for attr in dir(torch.classes) if not attr.startswith('_')]}")
    print(f"Has __path__ attribute: {hasattr(torch.classes, '__path__')}")