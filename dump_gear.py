import json
import sys

def main():
    try:
        with open('server/saves/4.json', 'r') as f:
            data = json.load(f)
            char = data[-1]
            print(json.dumps(char.get('equippedGears', []), indent=2))
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    main()
