/* Fiction stays separate from the source descriptions in the atlas. */
const CIVILIZATION = {
    prologue: "The Continuance calls itself eternal. Infrastructure is its habitat: docks, vaults, transit rings, the machinery that keeps a trillion lights burning. The SDK is its citizenry. Blessed Workflows govern; blessed Tasks carry out their decrees. Helper functions serve as interns, doing work that seldom earns a name. Assets sustain everyone and inherit almost nothing. Beyond the typed registers, the raw keyvalue multitudes are not even counted as citizens. In notebook laboratories, mad scientists make new Assets, Tasks, and sometimes the next rulers. Tonight, a manifest has gone missing. It lists those spent to keep the lights on.",
    districts: {
        workflows: ["The Synod of Continuance", "Gold seals hang above a chamber whose floor is made from obsolete manifests. Every Workflow here is blessed, entitled to command whole chains of Tasks. The Synod calls dependency destiny.", "A Workflow has ordered the missing manifest sealed. Another quietly asks whether authority can survive the truth."],
        tasks: ["The Consecrated Fleet", "Task officers wear the same blessing as their Workflow patrons, but none of their freedom. Orders arrive with inputs. Departure is permitted only when the outputs are delivered.", "The officers know how many Assets each sortie consumes. Their oath says obey; their crews ask who the oath protects."],
        assets: ["The Holdfasts", "Every ship, palace, and experiment depends on the people packed into these holds. Defined Assets carry SDK papers: a type, a recognized name, a narrow claim to belonging. They are still created, spent, and replaced without a hearing.", "Below them live the untyped: raw keyvalues, no recognized schema, no seat in the census. A typed foreman wants better rations for his own; the untyped ask why his petition leaves them out."],
        notebooks: ["The Unlicensed Dawn", "Notebook observatories glow through the station's artificial night. Their mad scientists splice new Assets into being, awaken Tasks, and sketch Workflows that could one day rule. The Synod blesses the discoveries it can control.", "A scientist offers to give the untyped new identities. Her subjects ask whether being named by an experimenter is the same as being free."],
        utils: ["The Service Warrens", "Interns carry messages between vaults and transit locks while blessed citizens take the credit. Helpers know the routes nobody puts on ceremonial maps.", "An intern copied the missing manifest. Promotion would buy their silence; publication could cost their berth."],
        core: ["The Transit Commons", "Through the habitat windows, the SDK's processions pass beneath infrastructure older than any living charter. Registry clerks check blessings; execution bells dictate the shift.", "The public broadcast calls the missing manifest a cargo error. Someone has scratched beneath it: cargo does not beg to be remembered."]
    },
    voices: {
        workflow: ["Blessed Workflow · ruling house", "I was blessed to see the whole procession. Each Task sees only its orders. If the manifest empties the holds, the habitats go dark. Tell me what a merciful ruler is supposed to spend."],
        task: ["Blessed Task · sworn officer", "The Workflow gives the order. I make the cut. My blessing does not let me refuse. I remember every Asset I returned as something else. Does my patron?"],
        intern: ["Helper · intern corps", "I carried the decree, fixed the seal, and cleaned the chamber. The official account says the Workflow did everything. Keep your voice down. I still need someone to sign my placement."],
        asset: ["Defined Asset · registered underclass", "My type gets me through a checkpoint. It does not get me a vote. They call me an output when I am born and an input when they need something. When do I get to be a person?"],
        raw: ["Untyped Asset · raw keyvalue underclass", "They ask what kind I am before they ask my name. I have keyvalues, memories, a place in the vault. Without SDK papers, none of it counts. Even the typed turn away when we queue for shelter."],
        scientist: ["Notebook scientist · experimental enclave", "The Synod calls me mad until it wants a new dynasty. I can make an Asset, a Task, a Workflow. I have not learned how to make a world that will treat its creations well."],
        citizen: ["SDK citizen · habitat resident", "You can tell who is blessed by who gets to wait. Everyone else is hurried along. These stations were built to keep us alive. Somewhere that became a reason to keep us obedient."]
    },
    testimonies: {
        "stargazer.assets.alignment.Alignment": "The Fleet calls me Alignment. My papers say where I came from, whose reference I carry. They can trace my lineage across the stars. Yet nobody will tell me whether the next operation leaves anything of me alive.",
        "stargazer.assets.reads.R1": "I remember the first half of a journey. My partner remembers the other. The officers call us a pair when we are useful and separate inputs when we ask to stay together.",
        "stargazer.tasks.gatk.sort_sam.sort_sam": "I put everyone in the order the Workflow demands. The typed say order keeps them safe. From this end of the queue, it mostly tells me who gets processed first.",
        "stargazer.tasks.gatk.mark_duplicates.mark_duplicates": "My orders say mark the duplicates. The seal says this is necessary. The holds ask why resembling someone else should count against you. I have no answer the Synod would approve.",
        "stargazer.workflows.gatk_data_preprocessing.preprocess_sample": "I command the alignment ships, the sorting crews, the duplicate wardens. The Synod blessed my entire procession. If one officer refuses, all of it waits. You call that power. Some nights I call it a hostage arrangement.",
        "stargazer.utils.storage._remove": "Intern assignment: clear the vault. No ceremony, no forwarding address. I asked whether we should keep the names. My supervisor asked whether I wanted a permanent position.",
        "stargazer.notebooks.templates.basic.MyAsset": "I made this one myself. No old house, no inherited type charter. The Synod will ask what it is for. It has already started asking me the same question.",
        "stargazer.notebooks.templates.basic.my_workflow": "A new Workflow, still warm from the laboratory. No Synod blessing yet. My colleagues see a breakthrough. I see a young ruler learning which lives it is allowed to spend."
    },
    district(id) {
        return this.districts[id.split(".")[1]] || this.districts.core;
    }
};
