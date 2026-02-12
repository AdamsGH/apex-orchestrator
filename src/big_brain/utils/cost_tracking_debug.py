"""Debug check for cost tracking."""
import litellm

def check_callback():
    print(f"[DEBUG] litellm.success_callback = {litellm.success_callback}")
    print(f"[DEBUG] litellm module id = {id(litellm)}")

if __name__ == "__main__":
    check_callback()
