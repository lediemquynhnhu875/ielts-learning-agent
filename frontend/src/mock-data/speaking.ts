/**
 * DỮ LIỆU GIẢ LẬP (mock) cho bộ đề Speaking, chưa lấy từ backend.
 * Bộ "part2-skill" lấy từ docs/speaking/examples/database-export-text.json
 * (target_band = null, status = spare, source = self_written).
 * Các bộ sp-002 … sp-006 viết tạm cho giao diện, mỗi bộ ứng với một cue card có sẵn
 * trong agent Speaking (`backend/src/ielts_agent/agents/speaking/questions.py`, `CUE_CARDS`),
 * nên nút "Vào phòng thi" mở đúng chủ đề đó ở agent (`/exam?topic=<cueCardId>`).
 */
import type { ContentItemBase } from "./types";

export type SpeakingExercise = ContentItemBase & {
  skill: "speaking";
  /** Tên ngắn của cue card, dùng cho tên thẻ `Speaking: <title>` (ui-rules #9). */
  title: string;
  /** Id cue card ở agent Speaking. */
  cueCardId: string;
  part1: string[];
  part2: { cue: string; points: string[]; explain: string | null };
  part3: string[];
  license: string;
  author: string;
};

export const speakingExercises: SpeakingExercise[] = [
  {
    id: "sp-001",
    skill: "speaking",
    title: "A useful skill",
    cueCardId: "part2-skill",
    topic: "part2-skill",
    targetBand: null,
    source: "self_written",
    license: "unconfirmed",
    author: "unconfirmed",
    status: "spare",
    model: null,
    promptVersion: null,
    createdAt: "2026-10-15T18:08:36Z",
    reportCount: 0,
    part1: [
      "Do you work or are you a student?",
      "What do you enjoy most about your studies or your work?",
      "Can you tell me about the place where you live?",
      "What do you like most about your hometown?",
    ],
    part2: {
      cue: "Describe a skill you learned that is useful to you.",
      points: ["what the skill is", "when and how you learned it", "how you use it now"],
      explain: "and explain why this skill is important to you.",
    },
    part3: [
      "Why is learning useful skills important in society today?",
      "How might this differ between younger and older generations?",
      "How would society change if the opposite were true?",
    ],
  },
];

type SetInput = {
  id: string;
  title: string;
  cueCardId: string;
  topic: string;
  targetBand: number;
  status: SpeakingExercise["status"];
  createdAt: string;
  part1: string[];
  cue: string;
  points: string[];
  explain: string;
  part3: string[];
};

/** Bộ đề viết tạm: nguồn self_written, chưa có model sinh. */
function speakingSet(input: SetInput): SpeakingExercise {
  const { cue, points, explain, ...rest } = input;
  return {
    ...rest,
    skill: "speaking",
    source: "self_written",
    license: "unconfirmed",
    author: "unconfirmed",
    model: null,
    promptVersion: null,
    reportCount: 0,
    part2: { cue, points, explain },
  };
}

speakingExercises.push(
  speakingSet({
    id: "sp-002",
    title: "A place to return to",
    cueCardId: "part2-place",
    topic: "Travel",
    targetBand: 6.0,
    status: "verified",
    createdAt: "2026-10-22T09:00:00+07:00",
    part1: ["Do you like travelling?", "How often do you go on trips?", "Do you prefer the mountains or the sea?"],
    cue: "Describe a place you have visited and would like to visit again.",
    points: ["where the place is", "when you went there", "what you did there"],
    explain: "and explain why you would like to return to this place.",
    part3: [
      "Why do some people like to visit the same place many times?",
      "How has tourism changed the places people visit in Vietnam?",
      "Should local people have a say in how tourist sites are developed?",
    ],
  }),
  speakingSet({
    id: "sp-003",
    title: "Someone who helped you",
    cueCardId: "part2-person",
    topic: "People",
    targetBand: 6.5,
    status: "verified",
    createdAt: "2026-10-24T14:30:00+07:00",
    part1: ["Who do you usually ask for advice?", "Do you like helping other people?", "Did you have a favourite teacher at school?"],
    cue: "Describe a person who helped you with something difficult.",
    points: ["who the person is", "what you needed help with", "how the person helped you"],
    explain: "and explain how you felt about receiving their help.",
    part3: [
      "Why are some people more willing to help others than others?",
      "Do you think people help each other less in big cities?",
      "Should schools teach children to volunteer in their community?",
    ],
  }),
  speakingSet({
    id: "sp-004",
    title: "An everyday object",
    cueCardId: "part2-object",
    topic: "Technology",
    targetBand: 5.5,
    status: "verified",
    createdAt: "2026-10-27T08:15:00+07:00",
    part1: ["What do you usually carry in your bag?", "Do you like buying new things?", "How do you feel when you lose something?"],
    cue: "Describe an object you use often in your daily life.",
    points: ["what the object is", "how you got it", "when and how you use it"],
    explain: "and explain how your daily life would be different without it.",
    part3: [
      "Why do people buy things they do not really need?",
      "How has technology changed the objects we use every day?",
      "Is it better to repair old things or buy new ones?",
    ],
  }),
  speakingSet({
    id: "sp-005",
    title: "A project with others",
    cueCardId: "part2-project",
    topic: "Work and study",
    targetBand: 7.0,
    status: "verified",
    createdAt: "2026-11-02T10:45:00+07:00",
    part1: ["Do you prefer working alone or in a group?", "What subject do you enjoy studying most?", "How do you usually plan your week?"],
    cue: "Describe a project you worked on with other people.",
    points: ["what the project was", "who you worked with", "what your role was"],
    explain: "and explain what you learned from working on this project.",
    part3: [
      "What makes a team work well together?",
      "Should students be graded as a group or as individuals?",
      "How will online tools change the way people work together?",
    ],
  }),
  speakingSet({
    id: "sp-006",
    title: "An activity to try",
    cueCardId: "part2-activity",
    topic: "Leisure",
    targetBand: 6.0,
    status: "spare",
    createdAt: "2026-11-05T16:20:00+07:00",
    part1: ["What do you do in your free time?", "Do you like trying new hobbies?", "Did you play any sports as a child?"],
    cue: "Describe an activity you would like to try in the future.",
    points: ["what the activity is", "where you would do it", "who you would like to do it with"],
    explain: "and explain why you are interested in trying this activity.",
    part3: [
      "Why do some people enjoy dangerous activities?",
      "Do young people today have less free time than in the past?",
      "Should the government spend more money on public sports facilities?",
    ],
  }),
);
