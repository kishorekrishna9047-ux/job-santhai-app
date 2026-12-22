package com.jobsanthai.service;

import com.jobsanthai.dto.*;
import com.jobsanthai.entity.CandidateProfile;
import com.jobsanthai.entity.ChatMessage;
import com.jobsanthai.entity.ChatSession;
import com.jobsanthai.entity.User;
import com.jobsanthai.repository.CandidateProfileRepository;
import com.jobsanthai.repository.ChatMessageRepository;
import com.jobsanthai.repository.ChatSessionRepository;
import com.jobsanthai.repository.UserRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

@Service
public class ChatService {

    public static final String STEP_ROLE = "ROLE";
    public static final String STEP_CITY = "CITY";
    public static final String STEP_SKILLS = "SKILLS";
    public static final String STEP_EXPERIENCE = "EXPERIENCE";
    public static final String STEP_SHIFT = "SHIFT";
    public static final String STEP_SALARY = "EXPECTED_SALARY";
    public static final String STEP_COMPLETED = "COMPLETED";

    private final UserRepository userRepository;
    private final CandidateProfileRepository profileRepository;
    private final ChatSessionRepository sessionRepository;
    private final ChatMessageRepository messageRepository;
    private final GeminiService geminiService;
    private final JobMatchingService jobMatchingService;

    public ChatService(
            UserRepository userRepository,
            CandidateProfileRepository profileRepository,
            ChatSessionRepository sessionRepository,
            ChatMessageRepository messageRepository,
            GeminiService geminiService,
            JobMatchingService jobMatchingService) {
        this.userRepository = userRepository;
        this.profileRepository = profileRepository;
        this.sessionRepository = sessionRepository;
        this.messageRepository = messageRepository;
        this.geminiService = geminiService;
        this.jobMatchingService = jobMatchingService;
    }

    @Transactional
    public ChatResponse startChat(String userEmail, String requestedLang) {
        User user = getUserByEmail(userEmail);
        String lang = normalizeLang(requestedLang != null ? requestedLang : user.getPreferredLanguage());

        CandidateProfile profile = profileRepository.findByUserId(user.getId())
                .orElseGet(() -> {
                    CandidateProfile p = new CandidateProfile();
                    p.setUser(user);
                    return profileRepository.save(p);
                });

        ChatSession session = sessionRepository.findTopByUserIdOrderByCreatedAtDesc(user.getId())
                .orElse(null);

        if (session == null) {
            session = new ChatSession();
            session.setUser(user);
            session.setLanguage(lang);
            String firstStep = determineNextStep(profile);
            session.setCurrentStep(firstStep);
            session.setStatus(STEP_COMPLETED.equals(firstStep) ? "READY_FOR_MATCH" : "ACTIVE");
            session = sessionRepository.save(session);

            String greeting = buildGreetingAndQuestion(user.getName(), firstStep, lang);
            saveMessage(session, "BOT", greeting, lang);
        } else {
            session.setLanguage(lang);
            sessionRepository.save(session);
        }

        List<ChatMessage> messages = messageRepository.findBySessionIdOrderByCreatedAtAscIdAsc(session.getId());
        String lastBotReply = messages.stream()
                .filter(m -> "BOT".equals(m.getSender()))
                .reduce((first, second) -> second)
                .map(ChatMessage::getMessageText)
                .orElse("");

        return buildResponse(session, profile, messages, lastBotReply);
    }

    @Transactional
    public ChatResponse processMessage(String userEmail, ChatMessageRequest request) {
        User user = getUserByEmail(userEmail);
        String lang = normalizeLang(request.getLanguage());

        ChatSession session;
        if (request.getSessionId() != null) {
            session = sessionRepository.findById(request.getSessionId())
                    .filter(s -> s.getUser().getId().equals(user.getId()))
                    .orElseThrow(() -> new IllegalArgumentException("Chat session not found"));
        } else {
            session = sessionRepository.findTopByUserIdOrderByCreatedAtDesc(user.getId())
                    .orElseGet(() -> {
                        ChatSession s = new ChatSession();
                        s.setUser(user);
                        s.setLanguage(lang);
                        s.setCurrentStep(STEP_ROLE);
                        return sessionRepository.save(s);
                    });
        }

        session.setLanguage(lang);
        CandidateProfile profile = profileRepository.findByUserId(user.getId())
                .orElseGet(() -> {
                    CandidateProfile p = new CandidateProfile();
                    p.setUser(user);
                    return profileRepository.save(p);
                });

        String userText = request.getMessage().trim();
        saveMessage(session, "USER", userText, lang);

        String botReply;
        String currentStep = session.getCurrentStep();

        if ("AWAITING_APPLY_CONFIRM".equals(session.getStatus())) {
            if (isAffirmative(userText)) {
                session.setStatus("APPLY_CONFIRMED");
                botReply = "ta".equals(lang)
                        ? "சரி! பரிந்துரைக்கப்பட்ட அனைத்து வேலைகளுக்கும் விண்ணப்பிக்கிறேன்..."
                        : "Great! Applying to all suggested jobs now...";
            } else if (isNegative(userText)) {
                session.setStatus("READY_FOR_MATCH");
                botReply = "ta".equals(lang)
                        ? "சரி, இப்போது விண்ணப்பிக்கவில்லை. தயாராக இருக்கும்போது 'apply' என்று சொல்லுங்கள்."
                        : "Okay, I won't apply right now. Say 'apply' whenever you are ready.";
            } else {
                botReply = "ta".equals(lang)
                        ? "அனைத்து 5 வேலைகளுக்கும் விண்ணப்பிக்கலாமா? 'Yes' அல்லது 'ஆம்' என்று சொல்லுங்கள்."
                        : "Apply to all 5 jobs? Please reply Yes or No.";
            }
        } else if (isProfileComplete(profile) && isApplyIntent(userText)) {
            session.setStatus("AWAITING_APPLY_CONFIRM");
            botReply = "ta".equals(lang)
                    ? "பரிந்துரைக்கப்பட்ட வேலைகளுக்கு விண்ணப்பிக்கலாமா? (Yes / No)"
                    : "Apply to the suggested jobs? (Yes / No)";
        } else {
            boolean wasComplete = isProfileComplete(profile);
            ExtractedProfileDto extracted = geminiService.extractProfileKeywords(userText, currentStep);
            if (geminiService.isSkipIntent(userText)) {
                if (STEP_SKILLS.equals(currentStep) && (extracted.getSkills() == null || extracted.getSkills().isBlank())) {
                    extracted.setSkills("Any");
                } else if (STEP_SALARY.equals(currentStep) && extracted.getExpectedSalary() == null) {
                    extracted.setExpectedSalary(0);
                }
            }
            boolean updated = mergeProfile(profile, extracted);
            profileRepository.save(profile);

            String nextStep = determineNextStep(profile);
            session.setCurrentStep(nextStep);

            if (STEP_COMPLETED.equals(nextStep)) {
                session.setStatus("READY_FOR_MATCH");
                int matchCount = jobMatchingService.getTopSuggestedJobs(userEmail).size();
                if (!updated && wasComplete) {
                    botReply = buildCompletedPrompt(lang, matchCount);
                } else {
                    botReply = buildMatchSummaryReply(profile, lang, matchCount);
                }
            } else {
                session.setStatus("ACTIVE");
                if (STEP_ROLE.equals(currentStep) && STEP_ROLE.equals(nextStep) && !updated) {
                    botReply = "ta".equals(lang)
                            ? "சரி! நீங்கள் எந்த வகையான வேலை தேடுகிறீர்கள்? (உதா: Driver, Flutter Developer, Data Entry)"
                            : "Sure! What type of job are you looking for? (e.g., Driver, Flutter Developer, Data Entry)";
                } else {
                    botReply = getQuestionForStep(nextStep, lang);
                }
            }
        }

        sessionRepository.save(session);
        saveMessage(session, "BOT", botReply, lang);

        List<ChatMessage> messages = messageRepository.findBySessionIdOrderByCreatedAtAscIdAsc(session.getId());
        return buildResponse(session, profile, messages, botReply);
    }

    private boolean mergeProfile(CandidateProfile profile, ExtractedProfileDto extracted) {
        if (extracted == null) return false;
        boolean changed = false;
        if (hasText(extracted.getRole())) {
            profile.setRole(extracted.getRole().trim());
            changed = true;
        }
        if (hasText(extracted.getCity())) {
            profile.setCity(extracted.getCity().trim());
            changed = true;
        }
        if (hasText(extracted.getSkills())) {
            profile.setSkills(extracted.getSkills().trim());
            changed = true;
        }
        if (hasText(extracted.getExperience())) {
            profile.setExperience(extracted.getExperience().trim());
            changed = true;
        }
        if (hasText(extracted.getShift())) {
            profile.setShift(extracted.getShift().trim());
            changed = true;
        }
        if (extracted.getExpectedSalary() != null && extracted.getExpectedSalary() >= 0) {
            profile.setExpectedSalary(extracted.getExpectedSalary());
            changed = true;
        }
        return changed;
    }

    private String buildMatchSummaryReply(CandidateProfile profile, String lang, int matchCount) {
        boolean ta = "ta".equals(lang);
        String role = hasText(profile.getRole()) ? profile.getRole() : "matching";
        String city = hasText(profile.getCity()) ? profile.getCity() : "your preferred location";
        if (matchCount == 0) {
            return ta
                    ? String.format("%s நகரத்தில் %s வேலைகள் எதுவும் தற்போது கிடைக்கவில்லை. வேறு நகரம் அல்லது வேலைப் பதவியை மாற்றிச் சொல்லுங்கள் (உதா: 'Trichy' அல்லது 'Flutter Developer').", city, role)
                    : String.format("I searched for %s jobs in %s, but no suitable matches were found in our database right now. You can update your location or role (e.g., 'Actually, I prefer Trichy instead').", role, city);
        }
        if (matchCount < 5) {
            return ta
                    ? String.format("நன்றி! உங்கள் தேவைகளுக்கு ஏற்ப %d பொருத்தமான வேலைகள் மட்டுமே கிடைத்துள்ளன. கீழே பாருங்கள்:", matchCount)
                    : String.format("Great! I found %d suitable matching %s for %s in %s. Here are the matches:",
                            matchCount, matchCount == 1 ? "job" : "jobs", role, city);
        }
        return ta
                ? "நன்றி! உங்கள் விவரங்கள் சேமிக்கப்பட்டன. உங்களுக்கான சிறந்த 5 வேலைகளைக் கீழே காட்டுகிறேன்."
                : String.format("Great! Let me show you the top 5 matching %s jobs in %s.", role, city);
    }

    private String buildCompletedPrompt(String lang, int matchCount) {
        boolean ta = "ta".equals(lang);
        if (matchCount == 0) {
            return ta
                    ? "தற்போது பொருத்தமான வேலைகள் இல்லை. நகரம் அல்லது வேலைப் பதவியை மாற்றலாம்."
                    : "No matching jobs were found for your current preferences. Try updating your city or job role.";
        }
        return ta
                ? String.format("உங்களுக்கான %d பொருத்தமான வேலைகள் கீழே உள்ளன. விண்ணப்பிக்க 'apply' என்று சொல்லுங்கள் அல்லது நகரம்/பதவியை மாற்றலாம்.", matchCount)
                : String.format("Here are your %d matching jobs. Say 'apply' to apply, or tell me if you'd like to change your city or role.", matchCount);
    }

    private String determineNextStep(CandidateProfile p) {
        if (!hasText(p.getRole())) return STEP_ROLE;
        if (!hasText(p.getCity())) return STEP_CITY;
        if (!hasText(p.getSkills())) return STEP_SKILLS;
        if (!hasText(p.getExperience())) return STEP_EXPERIENCE;
        if (!hasText(p.getShift())) return STEP_SHIFT;
        if (p.getExpectedSalary() == null) return STEP_SALARY;
        return STEP_COMPLETED;
    }

    private boolean isProfileComplete(CandidateProfile p) {
        return STEP_COMPLETED.equals(determineNextStep(p));
    }

    private String buildGreetingAndQuestion(String name, String step, String lang) {
        String question = STEP_COMPLETED.equals(step)
                ? ("ta".equals(lang)
                    ? "உங்கள் விவரங்கள் தயாராக உள்ளன. உங்களுக்கான சிறந்த 5 வேலைகளைப் பாருங்கள்!"
                    : "Your profile is already complete. Let me show your top 5 matching jobs!")
                : getQuestionForStep(step, lang);

        if ("ta".equals(lang)) {
            return "வணக்கம் " + name + "! நான் JobSanthai உதவியாளர். " + question;
        }
        return "Hello " + name + "! I am your JobSanthai assistant. " + question;
    }

    private String getQuestionForStep(String step, String lang) {
        boolean ta = "ta".equals(lang);
        return switch (step) {
            case STEP_ROLE -> ta
                    ? "நீங்கள் எந்த வேலைப் பதவியை (Job Role) தேடுகிறீர்கள்?"
                    : "What job role are you looking for?";
            case STEP_CITY -> ta
                    ? "நீங்கள் எந்த நகரத்தில் வேலை செய்ய விரும்புகிறீர்கள்? (உதா: திருச்சி, தஞ்சாவூர்)"
                    : "Which city do you prefer to work in? (e.g., Trichy, Thanjavur)";
            case STEP_SKILLS -> ta
                    ? "உங்களிடம் உள்ள முக்கிய திறன்கள் (Skills) என்ன? (வேண்டாம் என்றால் 'skip' என்று சொல்லுங்கள்)"
                    : "What are your key skills? (or type 'skip' if you prefer)";
            case STEP_EXPERIENCE -> ta
                    ? "உங்களுக்கு எத்தனை ஆண்டுகள் பணி அனுபவம் உள்ளது? (Fresher என்றால் 'Fresher' என்று சொல்லுங்கள்)"
                    : "How much work experience do you have? (Say 'Fresher' if none)";
            case STEP_SHIFT -> ta
                    ? "நீங்கள் Full-time, Part-time அல்லது Internship எதை விரும்புகிறீர்கள்?"
                    : "Do you prefer full-time, part-time, or an internship?";
            case STEP_SALARY -> ta
                    ? "மாதத்திற்கு எவ்வளவு சம்பளம் (Expected Salary) எதிர்பார்க்கிறீர்கள்? (வேண்டாம் என்றால் 'skip' என்று சொல்லுங்கள்)"
                    : "What is your expected monthly salary in INR? (or type 'skip')";
            default -> ta
                    ? "உங்கள் விவரங்கள் சேமிக்கப்பட்டன."
                    : "Your profile details are saved.";
        };
    }

    private boolean isApplyIntent(String text) {
        String lower = text.toLowerCase();
        return lower.contains("apply") || lower.contains("விண்ணப்ப");
    }

    private boolean isAffirmative(String text) {
        String lower = text.toLowerCase().trim();
        return lower.equals("yes") || lower.equals("y") || lower.equals("ok")
                || lower.equals("sure") || lower.equals("aam") || lower.equals("sari")
                || lower.contains("ஆம்") || lower.contains("சரி") || lower.contains("apply");
    }

    private boolean isNegative(String text) {
        String lower = text.toLowerCase().trim();
        return lower.equals("no") || lower.equals("n") || lower.equals("cancel")
                || lower.equals("illa") || lower.equals("vendam")
                || lower.contains("இல்லை") || lower.contains("வேண்டாம்");
    }

    private void saveMessage(ChatSession session, String sender, String text, String lang) {
        ChatMessage msg = new ChatMessage();
        msg.setSession(session);
        msg.setSender(sender);
        msg.setMessageText(text);
        msg.setLanguage(lang);
        messageRepository.save(msg);
    }

    private ChatResponse buildResponse(
            ChatSession session,
            CandidateProfile profile,
            List<ChatMessage> messages,
            String botReply) {
        ChatResponse response = new ChatResponse();
        response.setSessionId(session.getId());
        response.setLanguage(session.getLanguage());
        response.setCurrentStep(session.getCurrentStep());
        response.setProfileComplete(isProfileComplete(profile));
        response.setAwaitingApplyConfirmation("AWAITING_APPLY_CONFIRM".equals(session.getStatus()));
        response.setApplyConfirmed("APPLY_CONFIRMED".equals(session.getStatus()));
        response.setBotReply(botReply);
        response.setMessages(messages.stream()
                .map(m -> new ChatMessageDto(m.getId(), m.getSender(), m.getMessageText(), m.getLanguage(), m.getCreatedAt()))
                .toList());
        response.setProfile(new CandidateProfileDto(
                profile.getRole(),
                profile.getCity(),
                profile.getSkills(),
                profile.getExperience(),
                profile.getShift(),
                profile.getExpectedSalary()
        ));
        return response;
    }

    private User getUserByEmail(String email) {
        return userRepository.findByEmail(email.toLowerCase())
                .orElseThrow(() -> new IllegalArgumentException("User not found"));
    }

    private String normalizeLang(String lang) {
        return "ta".equalsIgnoreCase(lang) ? "ta" : "en";
    }

    private boolean hasText(String s) {
        return s != null && !s.isBlank();
    }
}
