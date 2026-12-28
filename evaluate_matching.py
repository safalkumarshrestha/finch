"""Small hand-written diagnostic, not a population accuracy estimate."""
import json
from Native.control_match import PARAMETERS,classifier

def evaluate():
    labels=('Display the map legend','Show the grid lines','Display the help tips',
            'Show the number lines','Display the sidebar','Show the status line',
            'Display the tools bar','Enable text wrapping','Use night theme','Show the spelling checker')
    rows=[]
    for k,label in enumerate(labels):
        prediction=classifier().predict(label)
        rows.append(dict(label=label,expected=k,predicted=prediction[0] if prediction else None))
    return dict(parameters=PARAMETERS,correct=sum(r['expected']==r['predicted'] for r in rows),
                abstained=sum(r['predicted'] is None for r in rows),
                wrong=sum(r['predicted'] not in (None,r['expected']) for r in rows),cases=rows)

if __name__=='__main__':print(json.dumps(evaluate(),indent=2))
